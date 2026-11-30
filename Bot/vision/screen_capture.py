from dataclasses import dataclass

from datetime import datetime, timezone

import cv2
import numpy as np

from playwright.sync_api import Page


@dataclass
class ScreenFrame:

    image: np.ndarray

    png_bytes: bytes

    timestamp: str

    render_version: str | None = None

    stable: bool = False


class ScreenCapture:

    def capture(self, page: Page) -> ScreenFrame:

        # Reset the page scroll position.

        page.evaluate(
            "window.scrollTo(0, 0)"
        )

        view = page.locator(
            ".poker-game-view"
        )

        # Record the currently rendered version.

        before = view.get_attribute(
            "data-render-version"
        )

        # Capture the entire page, not just the viewport.

        screenshot = page.screenshot(
            full_page=True,
            animations="disabled",
            caret="hide",
            scale="css",
        )

        # Check whether the game updated during capture.

        after = view.get_attribute(
            "data-render-version"
        )

        image = cv2.imdecode(
            np.frombuffer(
                screenshot,
                dtype=np.uint8,
            ),
            cv2.IMREAD_COLOR,
        )

        if image is None:

            raise RuntimeError(
                "Unable to decode screenshot."
            )

        return ScreenFrame(

            image=image,

            png_bytes=screenshot,

            timestamp=datetime.now(
                timezone.utc
            ).isoformat(),

            render_version=before,

            stable=(
                before is not None
                and before == after
            ),
        )

    @staticmethod
    def crop(
        frame: ScreenFrame,
        box: dict,
    ) -> np.ndarray:

        image_height, image_width = (
            frame.image.shape[:2]
        )

        x1 = max(
            0,
            round(box["x"]),
        )

        y1 = max(
            0,
            round(box["y"]),
        )

        x2 = min(
            image_width,
            round(
                box["x"] + box["width"]
            ),
        )

        y2 = min(
            image_height,
            round(
                box["y"] + box["height"]
            ),
        )

        if x2 <= x1 or y2 <= y1:

            raise ValueError(
                "Card is outside the captured page."
            )

        return frame.image[
            y1:y2,
            x1:x2,
        ].copy()