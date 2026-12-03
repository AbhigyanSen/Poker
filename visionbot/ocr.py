"""Text reading on screenshots: pixels in, text boxes out."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

BG = (17, 20, 14)  # page background (#0e1411) in BGR, used between packed regions


@dataclass
class TextBox:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    score: float

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


class OCR:
    def __init__(self, scale: float = 1.5):
        from rapidocr_onnxruntime import RapidOCR
        self.engine = RapidOCR()
        self.scale = scale  # upscaling helps with small fonts
        self.engine(np.full((64, 64, 3), 255, np.uint8), use_cls=False)  # warm-up

    def read(self, img: np.ndarray) -> list[TextBox]:
        s = self.scale
        if s != 1:
            img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
        result, _ = self.engine(img, use_cls=False)  # text is never rotated here
        boxes = []
        for item in result or []:
            pts, text, score = item[0], item[1], item[2]
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            boxes.append(TextBox(str(text).strip(), min(xs) / s, min(ys) / s,
                                 max(xs) / s, max(ys) / s, float(score)))
        return boxes

    def read_regions(self, img: np.ndarray, regions, gap: int = 16) -> list[list[TextBox]]:
        """Read several small regions in ONE pass: stack them into one image,
        read it, then map each box back to frame coordinates."""
        H, W = img.shape[:2]
        parts = []
        for x0, y0, x1, y1 in regions:
            x0, y0 = max(0, int(x0)), max(0, int(y0))
            x1, y1 = min(W, int(x1)), min(H, int(y1))
            parts.append((x0, y0, img[y0:y1, x0:x1]) if x1 - x0 >= 8 and y1 - y0 >= 8 else None)
        out = [[] for _ in regions]
        live = [p for p in parts if p is not None]
        if not live:
            return out
        cw = max(p[2].shape[1] for p in live)
        ch = sum(p[2].shape[0] for p in live) + gap * (len(live) + 1)
        canvas = np.empty((ch, cw, 3), np.uint8)
        canvas[:] = BG
        spans, y = [], gap
        for k, p in enumerate(parts):
            if p is None:
                continue
            x0, y0, crop = p
            h, w = crop.shape[:2]
            canvas[y:y + h, :w] = crop
            spans.append((k, y, y + h, x0, y0))
            y += h + gap
        for b in self.read(canvas):
            for k, cy0, cy1, x0, y0 in spans:
                if cy0 <= b.cy < cy1:
                    dy = y0 - cy0
                    out[k].append(TextBox(b.text, b.x0 + x0, b.y0 + dy, b.x1 + x0, b.y1 + dy, b.score))
                    break
        return out