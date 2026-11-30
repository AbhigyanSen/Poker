from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from config import (
    BotConfig,
    CARD_CODES,
    TEMPLATE_DIR,
)


@dataclass(frozen=True)
class CardDetection:

    code: str | None

    # face, hidden, empty, unknown
    card_type: str

    confidence: float
    margin: float = 0.0


class CardDetector:

    def __init__(
        self,
        config: BotConfig,
        template_directory: Path = TEMPLATE_DIR,
    ):

        self.config = config
        self.template_directory = template_directory

        self.templates = {}

        self._load_templates()

    @staticmethod
    def _normalize(image: np.ndarray) -> np.ndarray:

        image = cv2.resize(
            image,
            (100, 140),
            interpolation=cv2.INTER_CUBIC,
        )

        gray = cv2.cvtColor(
            image,
            cv2.COLOR_BGR2GRAY,
        )

        return cv2.GaussianBlur(
            gray,
            (3, 3),
            0,
        )

    def _load_templates(self):

        for code in CARD_CODES:

            path = (
                self.template_directory / f"{code}.png"
            )

            if not path.exists():

                raise FileNotFoundError(
                    f"Missing card template: {path}"
                )

            image = cv2.imread(str(path))

            if image is None:

                raise RuntimeError(
                    f"Unable to read template: {path}"
                )

            self.templates[code] = (
                self._normalize(image)
            )

    @staticmethod
    def _classify_background(
        image: np.ndarray,
    ) -> str:

        hsv = cv2.cvtColor(
            image,
            cv2.COLOR_BGR2HSV,
        )

        hue = hsv[:, :, 0]
        saturation = hsv[:, :, 1]
        brightness = hsv[:, :, 2]

        white_ratio = np.mean(
            (saturation < 45)
            & (brightness > 220)
        )

        blue_ratio = np.mean(
            (hue >= 90)
            & (hue <= 140)
            & (saturation > 70)
        )

        green_ratio = np.mean(
            (hue >= 35)
            & (hue < 90)
            & (saturation > 45)
        )

        if white_ratio > 0.40:
            return "face"

        if blue_ratio > 0.25:
            return "hidden"

        if green_ratio > 0.30:
            return "empty"

        return "unknown"

    @staticmethod
    def _similarity(
        first: np.ndarray,
        second: np.ndarray,
    ) -> float:

        score = cv2.matchTemplate(
            first,
            second,
            cv2.TM_CCOEFF_NORMED,
        )[0, 0]

        return float(score)

    def _compare(
        self,
        image: np.ndarray,
        template: np.ndarray,
    ) -> float:

        # Top-left rank and suit.
        rank_image = image[5:47, 4:42]
        rank_template = template[5:47, 4:42]

        # Central suit.
        suit_image = image[44:112, 20:80]
        suit_template = template[44:112, 20:80]

        rank_score = self._similarity(
            rank_image,
            rank_template,
        )

        suit_score = self._similarity(
            suit_image,
            suit_template,
        )

        return (
            0.65 * rank_score
            + 0.35 * suit_score
        )

    def detect(
        self,
        image: np.ndarray,
    ) -> CardDetection:

        card_type = self._classify_background(
            image
        )

        if card_type in ("hidden", "empty"):

            return CardDetection(
                code=None,
                card_type=card_type,
                confidence=0.0,
            )

        if card_type != "face":

            return CardDetection(
                code=None,
                card_type="unknown",
                confidence=0.0,
            )

        normalized = self._normalize(image)

        scores = [
            (
                code,
                self._compare(
                    normalized,
                    template,
                ),
            )
            for code, template in self.templates.items()
        ]

        scores.sort(
            key=lambda item: item[1],
            reverse=True,
        )

        best_code, best_score = scores[0]

        second_score = scores[1][1]

        margin = best_score - second_score

        if (
            best_score
            < self.config.minimum_card_confidence

            or margin
            < self.config.minimum_card_margin
        ):

            return CardDetection(
                code=None,
                card_type="unknown",
                confidence=best_score,
                margin=margin,
            )

        return CardDetection(
            code=best_code,
            card_type="face",
            confidence=best_score,
            margin=margin,
        )