import json

from pathlib import Path

from config import (
    DATASET_DIR,
    LOG_DIR,
)


def read_jsonl(path: Path) -> list[dict]:

    if not path.exists():
        return []

    with path.open(
        "r",
        encoding="utf-8",
    ) as file:

        return [
            json.loads(line)
            for line in file
            if line.strip()
        ]


class DatasetExporter:

    def __init__(
        self,
        log_directory: Path = LOG_DIR,
        dataset_directory: Path = DATASET_DIR,
    ):

        self.log_directory = log_directory
        self.dataset_directory = dataset_directory

    @staticmethod
    def _write_jsonl(
        path: Path,
        rows: list[dict],
    ):

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with path.open(
            "w",
            encoding="utf-8",
        ) as file:

            for row in rows:

                file.write(
                    json.dumps(
                        row,
                        ensure_ascii=False,
                        allow_nan=False,
                    )
                    + "\n"
                )

    def export(
        self,
        session_id: str,
    ) -> dict:

        decisions = read_jsonl(
            self.log_directory
            / "decisions"
            / f"{session_id}.jsonl"
        )

        hands = read_jsonl(
            self.log_directory
            / "hands"
            / f"{session_id}.jsonl"
        )

        completed_hands = {
            record["hand_number"]: record["payload"]

            for record in hands

            if record["event"] == "hand_completed"
        }

        execution_statuses = {}

        for record in decisions:

            if record["event"] != "action_execution":
                continue

            payload = record["payload"]

            decision_id = payload[
                "decision_id"
            ]

            execution_statuses.setdefault(
                decision_id,
                [],
            ).append(
                payload["status"]
            )

        raw_rows = []
        processed_rows = []

        for record in decisions:

            if record["event"] != "decision":
                continue

            payload = record["payload"]

            hand_number = record[
                "hand_number"
            ]

            decision_id = record[
                "event_id"
            ]

            final_hand = completed_hands.get(
                hand_number
            )

            statuses = execution_statuses.get(
                decision_id,
                [],
            )

            analysis = payload["analysis"]

            decision = analysis["decision"]

            row = {
                "schema_version": "1.0",

                "session_id": session_id,

                "room_id": record["room_id"],

                "hand_number": hand_number,

                "decision_id": decision_id,

                "timestamp": record["timestamp"],

                # PRE-DECISION FEATURES
                "features": {
                    **payload["observation"],
                    "observed_history": (
                        payload["observed_history"]
                    ),
                    "simulation": (
                        analysis["simulation"]
                    ),
                    "pot_odds": (
                        decision["pot_odds"]
                    ),
                    "estimated_call_ev": (
                        decision["estimated_call_ev"]
                    ),
                },

                # BEHAVIOUR POLICY ACTION
                "action": {
                    "type": decision["action"],
                    "amount": decision["amount"],
                    "reason": decision["reason"],
                    "strategy_version": (
                        decision["strategy_version"]
                    ),
                },

                "execution_statuses": statuses,

                # POST-DECISION OUTCOMES
                # Never include these fields in model inputs.
                "outcome": {
                    "result": (
                        final_hand["outcome"]
                        if final_hand
                        else None
                    ),

                    "net_chips": (
                        final_hand["net_chips"]
                        if final_hand
                        else None
                    ),

                    "net_big_blinds": (
                        final_hand["net_big_blinds"]
                        if final_hand
                        else None
                    ),

                    "opponent_cards": (
                        final_hand["opponent_cards"]
                        if final_hand
                        else None
                    ),

                    "final_community_cards": (
                        final_hand["community_cards"]
                        if final_hand
                        else None
                    ),

                    "analysis": (
                        final_hand["outcome_analysis"]
                        if final_hand
                        else None
                    ),
                },

                "metadata": {
                    "computation_time_ms": (
                        analysis["computation_time_ms"]
                    ),

                    "screenshot": payload[
                        "screenshot"
                    ],

                    "complete_hand": (
                        final_hand is not None
                    ),

                    "action_label_is_optimal": None,
                },
            }

            raw_rows.append(row)

            if (
                final_hand is not None
                and "state_changed_after_click" in statuses
                and "click_error" not in statuses
                and "decision_discarded" not in statuses
            ):

                processed_rows.append(row)

        raw_path = (
            self.dataset_directory
            / "raw"
            / f"{session_id}.jsonl"
        )

        processed_path = (
            self.dataset_directory
            / "processed"
            / f"{session_id}.jsonl"
        )

        self._write_jsonl(
            raw_path,
            raw_rows,
        )

        self._write_jsonl(
            processed_path,
            processed_rows,
        )

        return {
            "session_id": session_id,
            "raw_records": len(raw_rows),
            "processed_records": len(processed_rows),
            "raw_path": str(raw_path),
            "processed_path": str(processed_path),
        }