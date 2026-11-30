from collections import defaultdict

from agent.game_state import GameState


class GameMemory:

    def __init__(
        self,
        required_stable_observations: int = 2,
    ):

        self.required_stable_observations = (
            required_stable_observations
        )

        self._candidate_signature = None
        self._candidate_count = 0

        self.last_state: GameState | None = None

        self.observations = defaultdict(list)

        self.starting_stacks = {}

        self.completed_hands = set()

        self.decision_ids = defaultdict(list)

        self.submitted_actions = set()

        self.last_completed_hand = None
        self.last_completed_stack = None

    def is_stable(
        self,
        state: GameState,
    ) -> bool:

        signature = state.signature()

        if signature == self._candidate_signature:

            self._candidate_count += 1

        else:

            self._candidate_signature = signature

            self._candidate_count = 1

        return (
            self._candidate_count
            >= self.required_stable_observations
        )

    def reset_stability(self):

        self._candidate_signature = None
        self._candidate_count = 0

    def is_new_observation(
        self,
        state: GameState,
    ) -> bool:

        return (
            self.last_state is None
            or state.signature()
            != self.last_state.signature()
        )

    def record(
        self,
        state: GameState,
    ):

        hand_number = state.hand_number

        if hand_number > 0:

            if hand_number not in self.starting_stacks:

                if (
                    self.last_completed_hand
                    == hand_number - 1
                    and self.last_completed_stack is not None
                ):

                    self.starting_stacks[hand_number] = {
                        "chips": self.last_completed_stack,
                        "source": "previous_hand_final_balance",
                    }

                elif (
                    state.stage == "pre_flop"
                    and state.own_round_bet is not None
                ):

                    self.starting_stacks[hand_number] = {
                        "chips": (
                            state.own_chips
                            + state.own_round_bet
                        ),
                        "source": "observed_preflop_balance",
                    }

                else:

                    self.starting_stacks[hand_number] = {
                        "chips": None,
                        "source": "unknown",
                    }

            self.observations[hand_number].append(
                state.decision_features()
            )

        self.last_state = state

    def get_history(
        self,
        hand_number: int,
    ) -> list[dict]:

        return list(
            self.observations[hand_number]
        )

    @staticmethod
    def action_key(
        state: GameState,
    ) -> tuple:

        return (
            state.hand_number,
            state.stage,
            state.own_cards,
            state.community_cards,
            state.own_chips,
            state.opponent_chips,
            state.pot,
            state.to_call,
            state.legal_actions,
        )

    def action_already_submitted(
        self,
        state: GameState,
    ) -> bool:

        return (
            self.action_key(state)
            in self.submitted_actions
        )

    def mark_action_submitted(
        self,
        state: GameState,
        decision_id: str,
    ):

        self.submitted_actions.add(
            self.action_key(state)
        )

        self.decision_ids[
            state.hand_number
        ].append(decision_id)

    def finish_hand(
        self,
        state: GameState,
    ):

        self.completed_hands.add(
            state.hand_number
        )

        self.last_completed_hand = (
            state.hand_number
        )

        self.last_completed_stack = (
            state.own_chips
        )