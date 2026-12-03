"""The bot's eyes: a browser page showing ONE seat's view, exactly what a
human sitting in that seat sees (own cards face up, opponents' face down).

Rule: the bot side only calls grab(), which returns pixels.
Phase 2 will add mouse clicks here.
"""

import cv2
import numpy as np


def png_to_bgr(png: bytes) -> np.ndarray:
    return cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)


class Eye:
    def __init__(self, headless: bool = True, width: int = 1600, height: int = 1000):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        # a visible window ignores Windows display scaling, so it isn't zoomed to 125%
        args = [] if headless else ["--force-device-scale-factor=1"]
        self._browser = self._pw.chromium.launch(headless=headless, args=args)
        self.page = self._browser.new_page(viewport={"width": width, "height": height},
                                           device_scale_factor=1)

    def open(self, url: str) -> None:
        self.page.goto(url)

    def grab(self) -> np.ndarray:
        """One screenshot as a BGR image (always exact page pixels)."""
        return png_to_bgr(self.page.screenshot())

    def close(self) -> None:
        for step in (self._browser.close, self._pw.stop):
            try:
                step()
            except Exception:
                pass  # already gone (e.g. after Ctrl+C)