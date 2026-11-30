import argparse
import base64

from pathlib import Path

from playwright.sync_api import sync_playwright

from config import CARD_CODES, TEMPLATE_DIR


def build_templates(source_directory: Path):

    TEMPLATE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    missing = [
        code
        for code in CARD_CODES
        if not (source_directory / f"{code}.svg").is_file()
    ]

    if missing:

        raise FileNotFoundError(
            f"Missing SVG assets: {missing}"
        )

    with sync_playwright() as playwright:

        browser = playwright.chromium.launch(
            headless=True
        )

        page = browser.new_page(
            viewport={
                "width": 200,
                "height": 200,
            },
            device_scale_factor=1,
        )

        for code in CARD_CODES:

            source_file = (
                source_directory / f"{code}.svg"
            )

            encoded = base64.b64encode(
                source_file.read_bytes()
            ).decode("ascii")

            page.set_content(
                f"""
                <html>
                    <body style="margin: 0">
                        <img
                            src="data:image/svg+xml;base64,{encoded}"
                            style="
                                width: 100px;
                                height: 140px;
                                display: block;
                            "
                        />
                    </body>
                </html>
                """,
                wait_until="load",
            )

            output_file = (
                TEMPLATE_DIR / f"{code}.png"
            )

            page.locator("img").screenshot(
                path=str(output_file)
            )

            print(
                f"Generated template: {code}.png"
            )

        browser.close()

    print(
        f"\n52 templates generated in {TEMPLATE_DIR}"
    )


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--source",
        required=True,
        type=Path,
        help="Path to the original game's assets/cards directory",
    )

    args = parser.parse_args()

    build_templates(args.source)