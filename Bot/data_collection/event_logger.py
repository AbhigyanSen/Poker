import json

from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from uuid import uuid4

from config import (
    LOG_DIR,
    DATASET_DIR,
)


class EventLogger:

    STREAMS = (
        "application",
        "sessions",
        "decisions",
        "hands",
        "errors",
    )

    def __init__(
        self,
        room_id: str,
        log_directory: Path = LOG_DIR,
    ):

        self.session_id = uuid4().hex
        self.room_id = room_id

        self.log_directory = log_directory

        self.lock = Lock()

        self._initialize_directories()

    def _initialize_directories(self):

        for stream in self.STREAMS:

            (
                self.log_directory / stream
            ).mkdir(
                parents=True,
                exist_ok=True,
            )

        self.screenshot_directory = (
            self.log_directory
            / "screenshots"
            / self.session_id
        )

        self.screenshot_directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        for directory in (
            "raw",
            "processed",
            "exports",
        ):

            (
                DATASET_DIR / directory
            ).mkdir(
                parents=True,
                exist_ok=True,
            )

    def file_path(
        self,
        stream: str,
    ) -> Path:

        if stream not in self.STREAMS:

            raise ValueError(
                f"Unknown log stream: {stream}"
            )

        return (
            self.log_directory
            / stream
            / f"{self.session_id}.jsonl"
        )

    def write(
        self,
        stream: str,
        event: str,
        payload: dict,
        hand_number: int | None = None,
    ) -> str:

        event_id = uuid4().hex

        record = {
            "schema_version": "1.0",
            "event_id": event_id,
            "session_id": self.session_id,
            "room_id": self.room_id,
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat(),
            "event": event,
            "hand_number": hand_number,
            "payload": payload,
        }

        path = self.file_path(
            stream
        )

        with self.lock:

            with path.open(
                "a",
                encoding="utf-8",
            ) as file:

                file.write(
                    json.dumps(
                        record,
                        ensure_ascii=False,
                        allow_nan=False,
                    )
                    + "\n"
                )

                file.flush()

        return event_id

    def save_screenshot(
        self,
        png_bytes: bytes,
        hand_number: int | None = None,
    ) -> str:

        filename = (
            f"hand_{hand_number or 0}_"
            f"{uuid4().hex}.png"
        )

        path = (
            self.screenshot_directory
            / filename
        )

        path.write_bytes(
            png_bytes
        )

        return str(
            path.relative_to(
                self.log_directory
            )
        )

    def log_error(
        self,
        message: str,
        exception_type: str,
        hand_number: int | None = None,
        screenshot: str | None = None,
    ):

        return self.write(
            stream="errors",
            event="error",
            hand_number=hand_number,
            payload={
                "message": message,
                "exception_type": exception_type,
                "screenshot": screenshot,
            },
        )