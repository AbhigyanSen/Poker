# assets/cards/generate_cards.py

from pathlib import Path

from engine.card import Card
from engine.enums import Rank, Suit


CARD_DIRECTORY = Path(__file__).resolve().parent


def create_card_svg(card: Card) -> str:

    rank = "10" if card.rank == Rank.TEN else card.rank_symbol
    suit = card.suit_symbol

    color = "#DC2626" if card.color == "red" else "#111827"

    return f"""<svg xmlns="http://www.w3.org/2000/svg"
    width="100" height="140" viewBox="0 0 100 140">

    <rect x="1" y="1" width="98" height="138"
        rx="9" fill="#FFFFFF" stroke="#CBD5E1"
        stroke-width="2"/>

    <g fill="{color}" font-family="Arial, sans-serif"
        font-weight="bold">

        <text x="9" y="24" font-size="21">{rank}</text>

        <text x="10" y="43" font-size="18">{suit}</text>

        <text x="50" y="91" font-size="62"
            text-anchor="middle">{suit}</text>

        <g transform="rotate(180 50 70)">

            <text x="9" y="24" font-size="21">{rank}</text>

            <text x="10" y="43" font-size="18">{suit}</text>

        </g>

    </g>

</svg>"""


def create_card_back_svg() -> str:

    return """<svg xmlns="http://www.w3.org/2000/svg"
    width="100" height="140" viewBox="0 0 100 140">

    <defs>
        <pattern id="pattern"
            width="12" height="12"
            patternUnits="userSpaceOnUse">

            <path d="M0 0 L12 12 M12 0 L0 12"
                stroke="#93C5FD"
                stroke-width="1"
                opacity="0.45"/>

        </pattern>
    </defs>

    <rect x="1" y="1" width="98" height="138"
        rx="9" fill="#FFFFFF" stroke="#CBD5E1"/>

    <rect x="6" y="6" width="88" height="128"
        rx="6" fill="#1E3A8A"/>

    <rect x="10" y="10" width="80" height="120"
        rx="4" fill="url(#pattern)"
        stroke="#BFDBFE"/>

    <circle cx="50" cy="70" r="24"
        fill="#1E3A8A" stroke="#BFDBFE"
        stroke-width="2"/>

    <text x="50" y="84" font-size="42"
        fill="#FFFFFF" text-anchor="middle">♠</text>

</svg>"""


def create_empty_card_svg() -> str:

    return """<svg xmlns="http://www.w3.org/2000/svg"
    width="100" height="140" viewBox="0 0 100 140">

    <rect x="2" y="2" width="96" height="136"
        rx="9" fill="#FFFFFF" fill-opacity="0.04"
        stroke="#A7F3D0" stroke-opacity="0.5"
        stroke-width="2" stroke-dasharray="6 5"/>

</svg>"""


def generate_cards() -> Path:

    CARD_DIRECTORY.mkdir(
        parents=True,
        exist_ok=True,
    )

    for suit in Suit:

        for rank in Rank:

            card = Card(rank=rank, suit=suit)

            file_path = CARD_DIRECTORY / f"{card.code}.svg"

            file_path.write_text(
                create_card_svg(card),
                encoding="utf-8",
            )

    (CARD_DIRECTORY / "back.svg").write_text(
        create_card_back_svg(),
        encoding="utf-8",
    )

    (CARD_DIRECTORY / "empty.svg").write_text(
        create_empty_card_svg(),
        encoding="utf-8",
    )

    return CARD_DIRECTORY


if __name__ == "__main__":

    output_directory = generate_cards()

    print(f"54 card assets generated in {output_directory}")