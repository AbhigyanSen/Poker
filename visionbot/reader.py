"""One screenshot -> what a player at the table can see:
variant, players (names, stacks, me, dealer), my cards, board, shown cards.

The first read scans the whole table and remembers where the seats are.
Later reads only look at small regions (header, seat plates, pot area),
which is much faster. If a region no longer makes sense, it rescans.
"""

from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass, field

from .cards import CardReader, SeenCard
from .ocr import OCR, TextBox

TAGS = {"YOU", "BOT", "HUMAN", "D", "SB", "BB"}
GLUED_TAGS = ("HUMAN", "YOU", "BOT", "SB", "BB")  # OCR sometimes glues a tag to the name
CHIPS_RE = re.compile(r"^\s*(\d[\d,]*)\s*chips?\b", re.I)
POT_RE = re.compile(r"\bpot\s*(\d[\d,]*)", re.I)
WIN_RE = re.compile(r"\bwins?\s+\d+\s*chips", re.I)
HAND_RE = re.compile(r"hand\s*#?\s*(\d+)", re.I)
BLINDS_RE = re.compile(r"blinds\s*(\d+)\s*/\s*(\d+)", re.I)
OMAHA_RE = re.compile(r"omaha\s*([456])", re.I)
VARIANT_BY_CARDS = {2: "NLH", 4: "PLO4", 5: "PLO5", 6: "PLO6"}
STREET_BY_BOARD = {0: "preflop", 3: "flop", 4: "turn", 5: "river"}


@dataclass
class SeatRead:
    name: str
    stack: int
    x: float        # centre of the "N chips" text
    y: float
    tags: set = field(default_factory=set)
    cards: list = field(default_factory=list)

    @property
    def is_me(self) -> bool:
        return "YOU" in self.tags


@dataclass
class TableRead:
    variant: str | None
    variant_header: str | None
    variant_cards: str | None
    hand_no: int | None
    blinds: tuple | None
    players: list           # clockwise, starting with me
    me: SeatRead | None
    board: list
    pot: int | None
    street: str
    seconds: float
    mode: str               # "full" scan or "fast" region read


@dataclass
class _Layout:
    seats: list             # (name, x, y, is_me) from the last full scan
    pot: tuple | None       # (x, y) of the pot text


def _variant_from_header(text: str) -> str | None:
    m = OMAHA_RE.search(text)
    if m:
        return "PLO" + m.group(1)
    return "NLH" if "hold" in text.lower() else None


def _name_and_tags(words: list[str]) -> tuple[str, set]:
    name, tags = [], set()
    for w in words:
        w = w.strip(".,:;|()[]{}\"")
        t = w.upper().replace("0", "O")
        if t in TAGS:
            tags.add(t)
            continue
        changed = True
        while changed:
            changed = False
            for tag in GLUED_TAGS:
                if t.endswith(tag) and len(t) > len(tag):
                    tags.add(tag)
                    w, t = w[:-len(tag)], t[:-len(tag)]
                    changed = True
                    break
        if w and not w.isdigit():
            name.append(w)
    return " ".join(name), tags


def _text_line(boxes) -> str:
    return " ".join(b.text for b in sorted(boxes, key=lambda b: b.x0))


class TableReader:
    def __init__(self, ocr_scale: float = 1.5, feed_width: int = 380,
                 header_height: int = 56, card_threshold: float = 0.80):
        self.ocr = OCR(scale=ocr_scale)
        self.cards = CardReader(threshold=card_threshold)
        self.feed_width = feed_width        # right-hand feed panel is ignored
        self.header_height = header_height
        self.layout: _Layout | None = None

    def reset(self) -> None:
        self.layout = None

    def read(self, frame) -> TableRead:
        t0 = time.perf_counter()
        img = frame[:, : max(400, frame.shape[1] - self.feed_width)]
        H, W = img.shape[:2]
        seen = self.cards.find(img)

        got, mode = (self._fast(img), "fast") if self.layout else (None, "full")
        if got is None:
            got, mode = self._full(img), "full"
        header, seats, pot_box, pot, won = got

        board = self._assign_cards(seen, seats, pot_box)
        me = self._me(seats, W)
        players = self._clockwise(seats, me, pot_box, W, H)

        v_head = _variant_from_header(header)
        v_cards = VARIANT_BY_CARDS.get(len(me.cards)) if me and me.cards else None
        m = HAND_RE.search(header)
        hand_no = int(m.group(1)) if m else None
        m = BLINDS_RE.search(header)
        blinds = (int(m.group(1)), int(m.group(2))) if m else None
        street = "hand over" if won else STREET_BY_BOARD.get(len(board), "?")

        return TableRead(v_head or v_cards, v_head, v_cards, hand_no, blinds, players, me,
                         board, pot, street, time.perf_counter() - t0, mode)

    # ------------------------------------------------------- full scan
    def _full(self, img):
        H, W = img.shape[:2]
        boxes = self.ocr.read(img)
        header = _text_line(b for b in boxes if b.cy < self.header_height)
        body = [b for b in boxes if b.cy >= self.header_height]
        seats = self._seats(body)
        pot_box, pot = self._pot(body, W, H)
        won = any(WIN_RE.search(b.text) for b in body)
        if seats:
            self.layout = _Layout([(s.name, s.x, s.y, s.is_me) for s in seats],
                                  (pot_box.cx, pot_box.cy) if pot_box else None)
        return header, seats, pot_box, pot, won

    # ------------------------------------------------------- fast read
    def _fast(self, img):
        H, W = img.shape[:2]
        lay = self.layout
        px, py = lay.pot if lay.pot else (W / 2, H * 0.5)
        regions = [(0, 0, W, self.header_height)]
        regions += [(x - 120, y - 44, x + 120, y + 10) for _, x, y, _ in lay.seats]
        regions.append((px - 320, py - 22, px + 320, py + 190))  # pot + result banner
        res = self.ocr.read_regions(img, regions)

        header = _text_line(res[0])
        seats = []
        for (name, _x, _y, is_me), boxes in zip(lay.seats, res[1:-1]):
            chips = [b for b in boxes if CHIPS_RE.match(b.text)]
            if not chips:
                return None  # seat no longer readable where expected: rescan
            c = chips[0]
            above = sorted((o for o in boxes if o is not c and o.cy <= c.y0 + 1), key=lambda o: o.x0)
            _, tags = _name_and_tags([w for o in above for w in o.text.split()])
            if is_me:
                tags.add("YOU")
            else:
                tags.discard("YOU")
            stack = int(CHIPS_RE.match(c.text).group(1).replace(",", ""))
            seats.append(SeatRead(name, stack, c.cx, c.cy, tags))

        pot_box, pot = None, None
        for b in res[-1]:
            m = POT_RE.search(b.text)
            if m:
                pot_box, pot = b, int(m.group(1).replace(",", ""))
                break
        if lay.pot is None and pot_box:
            lay.pot = (pot_box.cx, pot_box.cy)
        won = any(WIN_RE.search(b.text) for b in res[-1])
        return header, seats, pot_box, pot, won

    # ------------------------------------------------------- pieces
    def _seats(self, body: list[TextBox]) -> list[SeatRead]:
        seats = []
        for b in body:
            m = CHIPS_RE.match(b.text)
            if not m:
                continue
            # the name line sits just above "N chips" on the same plate
            band = sorted((o for o in body if o is not b
                           and b.y0 - 32 <= o.cy <= b.y0 + 1
                           and abs(o.cx - b.cx) < 110
                           and not CHIPS_RE.match(o.text)), key=lambda o: o.x0)
            name, tags = _name_and_tags([w for o in band for w in o.text.split()])
            if not name and not tags:
                continue  # "N chips" with no plate above it: not a seat
            seats.append(SeatRead(name or "?", int(m.group(1).replace(",", "")), b.cx, b.cy, tags))
        return seats

    @staticmethod
    def _pot(body, W, H):
        cands = [(b, POT_RE.search(b.text)) for b in body]
        cands = [(b, m) for b, m in cands if m]
        if not cands:
            return None, None
        b, m = min(cands, key=lambda bm: (bm[0].cx - W / 2) ** 2 + (bm[0].cy - H / 2) ** 2)
        return b, int(m.group(1).replace(",", ""))

    @staticmethod
    def _assign_cards(seen: list[SeenCard], seats, pot_box) -> list[SeenCard]:
        best_by_code = {}
        for c in seen:  # a card can only exist once
            if c.code not in best_by_code or c.score > best_by_code[c.code].score:
                best_by_code[c.code] = c
        board = []
        for c in best_by_code.values():
            if pot_box and abs(c.cx - pot_box.cx) < 220 and pot_box.cy - 125 < c.cy < pot_box.cy - 25:
                board.append(c)
                continue
            owner, gap = None, None
            for s in seats:  # cards sit just above their seat plate
                dy = s.y - c.cy
                if abs(c.cx - s.x) < 135 and 30 < dy < 145:
                    if owner is None or abs(dy - 80) < gap:
                        owner, gap = s, abs(dy - 80)
            if owner:
                owner.cards.append(c)
            elif not pot_box:
                board.append(c)
        for s in seats:
            s.cards.sort(key=lambda c: c.x)
        return sorted(board, key=lambda c: c.x)

    @staticmethod
    def _me(seats, W):
        tagged = [s for s in seats if s.is_me]
        if tagged:
            return tagged[0]
        # fallback: the viewer always draws "you" at the bottom centre
        bottom = [s for s in seats if abs(s.x - W / 2) < W * 0.15]
        return max(bottom, key=lambda s: s.y) if bottom else None

    @staticmethod
    def _clockwise(seats, me, pot_box, W, H):
        cx, cy = (pot_box.cx, pot_box.cy) if pot_box else (W / 2, H * 0.47)

        def ang(s):
            return math.atan2(-(s.x - cx), s.y - cy)

        base = ang(me) if me else 0.0
        return sorted(seats, key=lambda s: (ang(s) - base) % (2 * math.pi))