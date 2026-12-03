"""Find and read playing cards in a screenshot (pixels only).

1. Card faces are near-white, so we look for white blobs of card height.
2. Inside each blob we slide small corner templates (rank + suit, drawn by
   the game itself during calibration) and keep the best matches.
   Fanned Omaha hands overlap, but each card's top-left corner stays visible.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import cv2
import numpy as np

RANKS = "23456789TJQKA"
SUITS = "cdhs"
ALL_CODES = [r + s for r in RANKS for s in SUITS]
TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), "templates")

# corner crop (x0, y0, x1, y1) inside one card, and card size, per drawing size
CROPS = {"big": (4, 3, 30, 41), "sm": (3, 3, 22, 32)}
CARD_SIZE = {"big": (64, 90), "sm": (44, 63)}
WHITE_MIN = 245  # card face is #fdfdfb


@dataclass
class SeenCard:
    code: str
    size: str
    x: int          # top-left of the card in the frame
    y: int
    score: float

    @property
    def cx(self) -> float:
        return self.x + CARD_SIZE[self.size][0] / 2

    @property
    def cy(self) -> float:
        return self.y + CARD_SIZE[self.size][1] / 2


def templates_ready(template_dir: str = TEMPLATE_DIR) -> bool:
    if not os.path.isdir(template_dir):
        return False
    have = set(os.listdir(template_dir))
    return all(f"{s}_{c}_0.png" in have for s in CROPS for c in ALL_CODES)


class CardReader:
    def __init__(self, template_dir: str = TEMPLATE_DIR, threshold: float = 0.80):
        if not templates_ready(template_dir):
            raise FileNotFoundError("No card templates yet: run calibration first.")
        self.threshold = threshold
        self.sets = {}  # size -> (codes, templates)
        for size in CROPS:
            codes, tpls = [], []
            for fn in sorted(os.listdir(template_dir)):
                parts = fn[:-4].split("_")
                if fn.endswith(".png") and len(parts) == 3 and parts[0] == size:
                    img = cv2.imread(os.path.join(template_dir, fn), cv2.IMREAD_COLOR)
                    if img is not None:
                        codes.append(parts[1])
                        tpls.append(img)
            if tpls:
                self.sets[size] = (codes, tpls)

    def find(self, img: np.ndarray) -> list[SeenCard]:
        mask = (img.min(axis=2) >= WHITE_MIN).astype(np.uint8)
        n, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=4)
        H, W = mask.shape
        found = []
        for i in range(1, n):
            x, y, w, h, _area = stats[i]
            if not (40 <= h <= 120 and w >= 18):
                continue  # too small/large to be a card (bubbles, text, etc.)
            x0, y0 = max(0, x - 4), max(0, y - 4)
            x1, y1 = min(W, x + w + 4), min(H, y + h + 4)
            found += self._match(img[y0:y1, x0:x1], x0, y0)
        # the same card can be hit twice (two sizes / two blobs): keep the best
        found.sort(key=lambda c: -c.score)
        kept = []
        for c in found:
            if all(abs(c.x - k.x) > 14 or abs(c.y - k.y) > 14 for k in kept):
                kept.append(c)
        return kept

    def _match(self, blob: np.ndarray, ox: int, oy: int) -> list[SeenCard]:
        out = []
        for size, (codes, tpls) in self.sets.items():
            th, tw = tpls[0].shape[:2]
            if blob.shape[0] < th or blob.shape[1] < tw:
                continue
            maps = np.stack([cv2.matchTemplate(blob, t, cv2.TM_CCOEFF_NORMED) for t in tpls])
            maps = np.nan_to_num(maps, nan=-1.0, posinf=-1.0, neginf=-1.0)
            best = maps.max(axis=0)
            which = maps.argmax(axis=0)
            cx0, cy0 = CROPS[size][:2]
            while True:
                y, x = np.unravel_index(int(np.argmax(best)), best.shape)
                s = float(best[y, x])
                if s < self.threshold:
                    break
                out.append(SeenCard(codes[int(which[y, x])], size, ox + x - cx0, oy + y - cy0, s))
                best[max(0, y - 20):y + 20, max(0, x - 18):x + 18] = -1.0
        return out