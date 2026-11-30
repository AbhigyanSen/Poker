# engine/betting.py

from engine.enums import PlayerAction
from engine.player import Player


class BettingRound:
    """
    No-limit heads-up betting.

    BET and RAISE amounts represent the player's total
    contribution to the current betting round, not the
    additional number of chips being committed.
    """

    def __init__(
        self,
        players: list[Player],
        big_blind: int,
        first_player_id: str,
    ) -> None:

        if len(players) != 2:
            raise ValueError("Heads-up betting requires two players.")

        self.players = players
        self.big_blind = big_blind

        self.current_bet = max(p.current_bet for p in players)
        self.last_full_raise = big_blind

        self.pending = {
            p.player_id
            for p in players
            if p.is_active
        }

        self._prune_pending()

        self.current_player_id = self._select_player(
            first_player_id
        )

    def _get_player(self, player_id: str) -> Player:
        for player in self.players:
            if player.player_id == player_id:
                return player

        raise ValueError("Unknown player.")

    def _get_opponent(self, player_id: str) -> Player:
        self._get_player(player_id)

        return next(
            p for p in self.players
            if p.player_id != player_id
        )

    def _select_player(
        self,
        preferred_id: str,
    ) -> str | None:

        if preferred_id in self.pending:
            return preferred_id

        for player in self.players:
            if player.player_id in self.pending:
                return player.player_id

        return None

    def _prune_pending(self) -> None:

        self.pending.intersection_update(
            p.player_id
            for p in self.players
            if p.is_active
        )

        if any(p.is_folded for p in self.players):
            self.pending.clear()
            return

        active_players = [
            p for p in self.players
            if p.is_active
        ]

        if len(active_players) == 1:
            player = active_players[0]

            if self.amount_to_call(player.player_id) == 0:
                self.pending.clear()

    def amount_to_call(self, player_id: str) -> int:
        player = self._get_player(player_id)

        return max(
            0,
            self.current_bet - player.current_bet,
        )

    def minimum_bet_to(self) -> int:

        if self.current_bet == 0:
            return self.big_blind

        return self.current_bet + self.last_full_raise

    def maximum_bet_to(self, player_id: str) -> int:
        player = self._get_player(player_id)

        return player.current_bet + player.chips

    def legal_actions(
        self,
        player_id: str,
    ) -> list[PlayerAction]:

        player = self._get_player(player_id)
        opponent = self._get_opponent(player_id)

        if (
            player_id != self.current_player_id
            or not player.is_active
            or self.is_complete
        ):
            return []

        actions: list[PlayerAction] = []

        to_call = self.amount_to_call(player_id)

        if to_call == 0:
            actions.append(PlayerAction.CHECK)
        else:
            actions.extend([
                PlayerAction.FOLD,
                PlayerAction.CALL,
            ])

        max_bet = self.maximum_bet_to(player_id)
        min_bet = self.minimum_bet_to()

        if opponent.is_active and max_bet >= min_bet:

            if self.current_bet == 0:
                actions.append(PlayerAction.BET)

            else:
                actions.append(PlayerAction.RAISE)

        if player.chips > 0 and (
            opponent.is_active
            or player.chips <= to_call
        ):
            actions.append(PlayerAction.ALL_IN)

        return actions

    def apply_action(
        self,
        player_id: str,
        action: PlayerAction,
        amount: int | None = None,
    ) -> str:

        action = PlayerAction(action)

        if action not in self.legal_actions(player_id):
            raise ValueError("Illegal action or incorrect player turn.")

        player = self._get_player(player_id)
        opponent = self._get_opponent(player_id)

        previous_bet = self.current_bet
        committed = 0

        if action == PlayerAction.FOLD:
            player.fold()

        elif action == PlayerAction.CHECK:
            pass

        elif action == PlayerAction.CALL:
            committed = min(
                self.amount_to_call(player_id),
                player.chips,
            )

            player.commit_chips(committed)

        elif action in (PlayerAction.BET, PlayerAction.RAISE):

            if type(amount) is not int:
                raise ValueError("An integer bet amount is required.")

            if not (
                self.minimum_bet_to()
                <= amount
                <= self.maximum_bet_to(player_id)
            ):
                raise ValueError("Invalid bet or raise amount.")

            committed = amount - player.current_bet

            player.commit_chips(committed)

        elif action == PlayerAction.ALL_IN:
            committed = player.chips
            player.commit_chips(committed)

        self.pending.discard(player_id)

        if player.current_bet > previous_bet:

            raise_size = player.current_bet - previous_bet

            if raise_size >= self.last_full_raise:
                self.last_full_raise = raise_size

            self.current_bet = player.current_bet

            self.pending = {
                p.player_id
                for p in self.players
                if p.player_id != player_id and p.is_active
            }

        self._prune_pending()

        self.current_player_id = self._select_player(
            opponent.player_id
        )

        if action == PlayerAction.FOLD:
            return f"{player.name} folded."

        if action == PlayerAction.CHECK:
            return f"{player.name} checked."

        if action == PlayerAction.CALL:
            return f"{player.name} called {committed} chips."

        if action == PlayerAction.BET:
            return f"{player.name} bet {committed} chips."

        if action == PlayerAction.RAISE:
            return f"{player.name} raised to {player.current_bet} chips."

        return f"{player.name} went all-in with {committed} chips."

    @property
    def is_complete(self) -> bool:
        return not self.pending