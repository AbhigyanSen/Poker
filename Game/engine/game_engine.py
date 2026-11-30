# engine/game_engine.py

from engine.betting import BettingRound
from engine.deck import Deck
from engine.enums import GameStage, PlayerAction
from engine.game_state import GameState
from engine.hand_evaluator import HandEvaluator
from engine.player import Player
from engine.pot_manager import PotManager
from engine.table import Table


class GameEngine:
    """
    Standalone, two-player Texas Hold'em engine.

    All game mutations must be serialized by the service layer.
    """

    def __init__(self, table: Table) -> None:

        self.table = table
        self.deck = Deck()

        self.state = GameState()

        self.hand_evaluator = HandEvaluator()
        self.pot_manager = PotManager()

        self.betting_round: BettingRound | None = None

        self._initial_chip_total = sum(
            player.chips for player in table.players
        )

    def add_player(self, player: Player) -> None:

        if self.state.stage != GameStage.WAITING:
            raise ValueError("Cannot join an ongoing game.")

        self.table.add_player(player)

        self._initial_chip_total += player.chips

        self.state.add_log(f"{player.name} joined the table.")
        self.state.increment_version()

    def start_hand(self) -> None:

        if self.state.stage not in (
            GameStage.WAITING,
            GameStage.COMPLETED,
        ):
            raise ValueError("A hand is already in progress.")

        if not self.table.can_start_hand:
            raise ValueError("Two players with available chips are required.")

        if self.state.hand_number > 0:
            self.table.rotate_dealer()

        self.state.reset_for_new_hand()

        self.deck.reset()
        self.deck.shuffle()

        self.betting_round = None

        for player in self.table.players:
            player.reset_for_new_hand()

        self.state.add_log(
            f"Hand #{self.state.hand_number} started."
        )

        self.state.add_log(
            f"Dealer: {self.table.dealer.name}"
        )

        self._post_blinds()
        self._deal_hole_cards()

        self._initialize_betting_round(
            first_player_id=self.table.small_blind_player.player_id
        )

        self._advance_if_ready()
        self._assert_chip_conservation()

        self.state.increment_version()

    def _post_blinds(self) -> None:

        small_blind_player = self.table.small_blind_player
        big_blind_player = self.table.big_blind_player

        small_blind_amount = min(
            self.table.small_blind,
            small_blind_player.chips,
        )

        big_blind_amount = min(
            self.table.big_blind,
            big_blind_player.chips,
        )

        small_blind_player.commit_chips(small_blind_amount)
        big_blind_player.commit_chips(big_blind_amount)

        self.state.add_log(
            f"{small_blind_player.name} posted "
            f"small blind: {small_blind_amount}."
        )

        self.state.add_log(
            f"{big_blind_player.name} posted "
            f"big blind: {big_blind_amount}."
        )

    def _deal_hole_cards(self) -> None:

        deal_order = [
            self.table.small_blind_player,
            self.table.big_blind_player,
        ]

        for _ in range(2):
            for player in deal_order:
                player.receive_cards(self.deck.draw(1))

        self.state.add_log(
            "Two private cards dealt to each player."
        )

    def _initialize_betting_round(
        self,
        first_player_id: str,
    ) -> None:

        self.betting_round = BettingRound(
            players=self.table.players,
            big_blind=self.table.big_blind,
            first_player_id=first_player_id,
        )

        self._sync_betting_state()

    def _sync_betting_state(self) -> None:

        if self.betting_round is None:
            self.state.current_player_id = None
            self.state.current_bet = 0
            return

        self.state.current_player_id = (
            self.betting_round.current_player_id
        )

        self.state.current_bet = (
            self.betting_round.current_bet
        )

    def perform_action(
        self,
        player_id: str,
        action: PlayerAction | str,
        amount: int | None = None,
        expected_version: int | None = None,
    ) -> None:

        if (
            expected_version is not None
            and expected_version != self.state.version
        ):
            raise ValueError(
                "Game state has changed. Refresh and try again."
            )

        if self.state.stage not in (
            GameStage.PRE_FLOP,
            GameStage.FLOP,
            GameStage.TURN,
            GameStage.RIVER,
        ):
            raise ValueError("No active betting round.")

        if self.betting_round is None:
            raise ValueError("Betting round has not been initialized.")

        message = self.betting_round.apply_action(
            player_id=player_id,
            action=PlayerAction(action),
            amount=amount,
        )

        self.state.add_log(message)

        self._sync_betting_state()
        self._advance_if_ready()

        self._assert_chip_conservation()
        self.state.increment_version()

    def _advance_if_ready(self) -> None:

        while not self.state.is_completed:

            remaining_players = [
                player
                for player in self.table.players
                if not player.is_folded
            ]

            if len(remaining_players) == 1:

                self._complete_hand(
                    winner_ids=[remaining_players[0].player_id]
                )

                return

            if (
                self.betting_round is None
                or not self.betting_round.is_complete
            ):
                return

            self._advance_stage()

    def _advance_stage(self) -> None:

        for player in self.table.players:
            player.reset_for_new_round()

        if self.state.stage == GameStage.PRE_FLOP:

            self.deck.burn()

            self.state.community_cards.extend(
                self.deck.draw(3)
            )

            self.state.stage = GameStage.FLOP

            self.state.add_log("Flop cards revealed.")

        elif self.state.stage == GameStage.FLOP:

            self.deck.burn()

            self.state.community_cards.extend(
                self.deck.draw(1)
            )

            self.state.stage = GameStage.TURN

            self.state.add_log("Turn card revealed.")

        elif self.state.stage == GameStage.TURN:

            self.deck.burn()

            self.state.community_cards.extend(
                self.deck.draw(1)
            )

            self.state.stage = GameStage.RIVER

            self.state.add_log("River card revealed.")

        elif self.state.stage == GameStage.RIVER:

            self._showdown()
            return

        else:
            raise ValueError("Invalid game stage.")

        # Heads-up post-flop:
        # The non-dealer (big blind) acts first.

        self._initialize_betting_round(
            first_player_id=self.table.big_blind_player.player_id
        )

    def _showdown(self) -> None:

        self.state.stage = GameStage.SHOWDOWN
        self.state.showdown = True

        self.state.add_log("Showdown started.")

        hand_values = {}

        for player in self.table.players:

            if player.is_folded:
                continue

            hand_value = self.hand_evaluator.evaluate_holdem(
                hole_cards=player.hole_cards,
                community_cards=self.state.community_cards,
            )

            hand_values[player.player_id] = hand_value

            self.state.hand_results[player.player_id] = (
                hand_value.name
            )

            self.state.add_log(
                f"{player.name}: {hand_value.name}."
            )

        best_hand = max(hand_values.values())

        winner_ids = [
            player_id
            for player_id, hand_value in hand_values.items()
            if hand_value == best_hand
        ]

        self._complete_hand(winner_ids)

    def _complete_hand(
        self,
        winner_ids: list[str],
    ) -> None:

        refunds = self.pot_manager.refund_uncalled_bet(
            self.table.players
        )

        for player_id, amount in refunds.items():

            player = self.table.get_player(player_id)

            self.state.add_log(
                f"{amount} uncalled chips returned to {player.name}."
            )

        pot, payouts = self.pot_manager.distribute(
            players=self.table.players,
            winner_ids=winner_ids,
            odd_chip_priority=[
                self.table.big_blind_player.player_id,
                self.table.small_blind_player.player_id,
            ],
        )

        self.state.winner_ids = winner_ids
        self.state.payouts = payouts
        self.state.last_pot = pot

        self.state.stage = GameStage.COMPLETED

        self.betting_round = None

        self._sync_betting_state()

        if len(winner_ids) > 1:
            self.state.add_log("The hand ended in a tie.")

        for player_id, amount in payouts.items():

            player = self.table.get_player(player_id)

            self.state.add_log(
                f"{player.name} won {amount} chips from the pot."
            )

        if not self.table.can_start_hand:
            self.state.add_log("Match completed: a player is out of chips.")

        self._assert_chip_conservation()

    def _assert_chip_conservation(self) -> None:

        player_chips = sum(
            player.chips
            for player in self.table.players
        )

        committed_chips = self.pot_manager.total_pot(
            self.table.players
        )

        if player_chips + committed_chips != self._initial_chip_total:
            raise RuntimeError("Chip conservation invariant violated.")

    def get_legal_actions(
        self,
        player_id: str,
    ) -> list[str]:

        if self.betting_round is None:
            return []

        return [
            action.value
            for action in self.betting_round.legal_actions(player_id)
        ]

    def get_pot(self) -> int:

        if self.state.is_completed:
            return self.state.last_pot

        return self.pot_manager.total_pot(
            self.table.players
        )

    def get_player_view(self, player_id: str) -> dict:
        """
        Return a sanitized game state for a single player.

        Never expose the deck, future community cards or
        another player's private cards before showdown.
        """

        viewer = self.table.get_player(player_id)

        players = []

        for player in self.table.players:

            reveal_cards = (
                player.player_id == player_id
                or (
                    self.state.showdown
                    and not player.is_folded
                )
            )

            public_player = player.to_public_dict(
                reveal_cards=reveal_cards
            )

            public_player["is_you"] = (
                player.player_id == player_id
            )

            public_player["is_dealer"] = (
                self.table.is_full
                and self.table.dealer.player_id == player.player_id
            )

            public_player["is_small_blind"] = (
                self.table.is_full
                and self.table.small_blind_player.player_id
                == player.player_id
            )

            public_player["is_big_blind"] = (
                self.table.is_full
                and self.table.big_blind_player.player_id
                == player.player_id
            )

            players.append(public_player)

        legal_actions = self.get_legal_actions(player_id)

        to_call = 0
        minimum_bet_to = 0
        maximum_bet_to = 0

        if self.betting_round is not None:

            to_call = min(
                viewer.chips,
                self.betting_round.amount_to_call(player_id),
            )

            minimum_bet_to = (
                self.betting_round.minimum_bet_to()
            )

            maximum_bet_to = (
                self.betting_round.maximum_bet_to(player_id)
            )

        current_hand_name = None

        if (
            len(viewer.hole_cards) == 2
            and len(self.state.community_cards) >= 3
        ):
            current_hand_name = (
                self.hand_evaluator.evaluate_holdem(
                    viewer.hole_cards,
                    self.state.community_cards,
                ).name
            )

        return {
            "table_id": self.table.table_id,
            "player_id": player_id,
            "version": self.state.version,
            "hand_number": self.state.hand_number,
            "stage": self.state.stage.value,

            "players": players,

            "community_cards": [
                card.to_dict()
                for card in self.state.community_cards
            ],

            "pot": self.get_pot(),

            "small_blind": self.table.small_blind,
            "big_blind": self.table.big_blind,

            "current_player_id": self.state.current_player_id,

            "is_your_turn": (
                self.state.current_player_id == player_id
            ),

            "current_bet": self.state.current_bet,
            "current_hand_name": current_hand_name,

            "legal_actions": legal_actions,
            "to_call": to_call,
            "minimum_bet_to": minimum_bet_to,
            "maximum_bet_to": maximum_bet_to,

            "winner_ids": list(self.state.winner_ids),
            "payouts": dict(self.state.payouts),
            "hand_results": dict(self.state.hand_results),

            "showdown": self.state.showdown,

            "can_start_next_hand": (
                self.state.is_completed
                and self.table.can_start_hand
            ),

            "match_over": (
                self.state.is_completed
                and not self.table.can_start_hand
            ),

            "logs": list(self.state.logs),
        }