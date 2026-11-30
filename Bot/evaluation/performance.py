import csv
import json

from pathlib import Path

from config import (
    LOG_DIR,
    DATASET_DIR,
)

from data_collection.dataset_exporter import (
    read_jsonl,
)


class PerformanceEvaluator:

    def __init__(
        self,
        log_directory: Path = LOG_DIR,
        dataset_directory: Path = DATASET_DIR,
    ):

        self.log_directory = log_directory
        self.dataset_directory = dataset_directory

    def evaluate(
        self,
        session_id: str,
    ) -> dict:

        records = read_jsonl(
            self.log_directory
            / "hands"
            / f"{session_id}.jsonl"
        )

        hands = [
            record["payload"]

            for record in records

            if record["event"] == "hand_completed"
        ]

        incomplete_hands = sum(
            record["event"] == "hand_incomplete"
            for record in records
        )

        wins = sum(
            hand["outcome"] == "win"
            for hand in hands
        )

        losses = sum(
            hand["outcome"] == "loss"
            for hand in hands
        )

        ties = sum(
            hand["outcome"] == "tie"
            for hand in hands
        )

        total = len(hands)

        known_chip_results = [
            hand["net_chips"]
            for hand in hands
            if hand["net_chips"] is not None
        ]

        known_big_blind_results = [
            hand["net_big_blinds"]
            for hand in hands
            if hand["net_big_blinds"] is not None
        ]

        net_chips = (
            sum(known_chip_results)
            if known_chip_results
            else None
        )

        bb_per_100 = (
            sum(known_big_blind_results)
            / len(known_big_blind_results)
            * 100
            if known_big_blind_results
            else None
        )

        decisions = read_jsonl(
            self.log_directory
            / "decisions"
            / f"{session_id}.jsonl"
        )

        decision_times = [
            record["payload"]["analysis"][
                "computation_time_ms"
            ]

            for record in decisions

            if record["event"] == "decision"
        ]

        summary = {
            "session_id": session_id,
            "completed_hands": total,
            "incomplete_hands": incomplete_hands,
            "wins": wins,
            "losses": losses,
            "ties": ties,

            "win_rate_percent": (
                round(wins / total * 100, 2)
                if total
                else None
            ),

            "hands_with_known_chip_results": (
                len(known_chip_results)
            ),

            "net_chips_known_hands": net_chips,

            "bb_per_100_known_hands": (
                round(bb_per_100, 4)
                if bb_per_100 is not None
                else None
            ),

            "total_decisions": len(decision_times),

            "average_decision_time_ms": (
                round(
                    sum(decision_times)
                    / len(decision_times),
                    3,
                )
                if decision_times
                else None
            ),
        }

        self._export_summary(
            session_id,
            summary,
            hands,
        )

        return summary

    def _export_summary(
        self,
        session_id: str,
        summary: dict,
        hands: list[dict],
    ):

        export_directory = (
            self.dataset_directory
            / "exports"
        )

        export_directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        json_path = (
            export_directory
            / f"{session_id}_performance.json"
        )

        json_path.write_text(
            json.dumps(
                summary,
                indent=4,
            ),
            encoding="utf-8",
        )

        csv_path = (
            export_directory
            / f"{session_id}_hands.csv"
        )

        with csv_path.open(
            "w",
            newline="",
            encoding="utf-8",
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=[
                    "hand_number",
                    "outcome",
                    "starting_chips",
                    "ending_chips",
                    "net_chips",
                    "net_big_blinds",
                    "final_pot",
                    "termination_type",
                ],
            )

            writer.writeheader()

            for hand in hands:

                writer.writerow({
                    "hand_number": hand["hand_number"],
                    "outcome": hand["outcome"],
                    "starting_chips": hand["starting_chips"],
                    "ending_chips": hand["ending_chips"],
                    "net_chips": hand["net_chips"],
                    "net_big_blinds": hand["net_big_blinds"],
                    "final_pot": hand["final_pot"],
                    "termination_type": (
                        hand["outcome_analysis"][
                            "termination_type"
                        ]
                    ),
                })