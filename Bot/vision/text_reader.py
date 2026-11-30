from collections import defaultdict
from dataclasses import dataclass
from statistics import mean

import cv2
import numpy as np
import pytesseract

from config import BotConfig


@dataclass(frozen=True)
class TextLine:

    text: str

    x: int
    y: int

    width: int
    height: int

    confidence: float


class TextReader:

    def __init__(self, config: BotConfig):

        if config.tesseract_path:

            pytesseract.pytesseract.tesseract_cmd = (
                config.tesseract_path
            )

        # Fail early if Tesseract is not installed.
        pytesseract.get_tesseract_version()

    def read_lines(
        self,
        image: np.ndarray,
    ) -> list[TextLine]:

        scale = 1.5

        enlarged = cv2.resize(
            image,
            None,
            fx=scale,
            fy=scale,
            interpolation=cv2.INTER_CUBIC,
        )

        rgb = cv2.cvtColor(
            enlarged,
            cv2.COLOR_BGR2RGB,
        )

        result = pytesseract.image_to_data(
            rgb,
            config="--oem 3 --psm 11",
            output_type=pytesseract.Output.DICT,
        )

        groups = defaultdict(list)

        for index, value in enumerate(result["text"]):

            value = value.strip()

            if not value:
                continue

            confidence = float(
                result["conf"][index]
            )

            if confidence < 0:
                continue

            key = (
                result["block_num"][index],
                result["par_num"][index],
                result["line_num"][index],
            )

            groups[key].append({
                "text": value,
                "confidence": confidence,
                "x": result["left"][index],
                "y": result["top"][index],
                "width": result["width"][index],
                "height": result["height"][index],
            })

        lines = []

        for words in groups.values():

            words.sort(
                key=lambda word: word["x"]
            )

            x1 = min(
                word["x"]
                for word in words
            )

            y1 = min(
                word["y"]
                for word in words
            )

            x2 = max(
                word["x"] + word["width"]
                for word in words
            )

            y2 = max(
                word["y"] + word["height"]
                for word in words
            )

            lines.append(
                TextLine(
                    text=" ".join(
                        word["text"]
                        for word in words
                    ),
                    x=round(x1 / scale),
                    y=round(y1 / scale),
                    width=round((x2 - x1) / scale),
                    height=round((y2 - y1) / scale),
                    confidence=round(
                        mean(
                            word["confidence"]
                            for word in words
                        ) / 100,
                        4,
                    ),
                )
            )

        return sorted(
            lines,
            key=lambda line: (
                line.y,
                line.x,
            ),
        )

    def read_text(
        self,
        image: np.ndarray,
    ) -> str:

        return "\n".join(
            line.text
            for line in self.read_lines(image)
        )