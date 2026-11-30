# engine/pot_manager.py

from engine.player import Player


class PotManager:

    @staticmethod
    def total_pot(players: list[Player]) -> int:
        return sum(player.total_contribution for player in players)

    @staticmethod
    def refund_uncalled_bet(players: list[Player]) -> dict[str, int]:
        """
        Heads-up poker only.

        Return unmatched chips when one player has contributed
        more than the other player can or chooses to match.
        """

        if len(players) != 2:
            raise ValueError("Only heads-up poker is supported.")

        first, second = sorted(
            players,
            key=lambda p: p.total_contribution,
            reverse=True,
        )

        difference = (
            first.total_contribution - second.total_contribution
        )

        if difference <= 0:
            return {}

        first.refund_chips(difference)

        return {first.player_id: difference}

    @classmethod
    def distribute(
        cls,
        players: list[Player],
        winner_ids: list[str],
        odd_chip_priority: list[str],
    ) -> tuple[int, dict[str, int]]:

        if not winner_ids:
            raise ValueError("At least one winner is required.")

        player_map = {
            player.player_id: player
            for player in players
        }

        if len(winner_ids) != len(set(winner_ids)):
            raise ValueError("Duplicate winners.")

        if any(
            player_id not in player_map
            for player_id in winner_ids
        ):
            raise ValueError("Invalid winner ID.")

        pot = cls.total_pot(players)

        share, remainder = divmod(pot, len(winner_ids))

        payouts = {
            player_id: share
            for player_id in winner_ids
        }

        priority = [
            player_id
            for player_id in odd_chip_priority
            if player_id in winner_ids
        ]

        if set(priority) != set(winner_ids):
            raise ValueError("Invalid odd-chip priority.")

        for index in range(remainder):
            payouts[priority[index]] += 1

        for player_id, amount in payouts.items():
            player_map[player_id].receive_winnings(amount)

        for player in players:
            player.current_bet = 0
            player.total_contribution = 0

        return pot, payouts