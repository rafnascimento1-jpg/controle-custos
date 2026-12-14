from pathlib import Path

from PIL import Image, ImageDraw


ICONS_DIR = Path(__file__).parent / "icons"
BACKGROUND = "#0e1117"
GREEN = "#2ea043"
WHITE = "#ffffff"


def create_icon(size: int) -> None:
    image = Image.new("RGB", (size, size), BACKGROUND)
    draw = ImageDraw.Draw(image)

    center = size / 2
    radius = size * 0.36
    draw.ellipse(
        (center - radius, center - radius, center + radius, center + radius),
        fill=GREEN,
    )

    stroke = max(4, round(size * 0.075))
    dollar_path = [
        (center + size * 0.15, center - size * 0.17),
        (center + size * 0.08, center - size * 0.23),
        (center - size * 0.07, center - size * 0.23),
        (center - size * 0.16, center - size * 0.15),
        (center - size * 0.13, center - size * 0.04),
        (center + size * 0.11, center + size * 0.04),
        (center + size * 0.15, center + size * 0.15),
        (center + size * 0.06, center + size * 0.23),
        (center - size * 0.09, center + size * 0.23),
        (center - size * 0.17, center + size * 0.16),
    ]
    draw.line(dollar_path, fill=WHITE, width=stroke, joint="curve")
    draw.line(
        (center, center - size * 0.31, center, center + size * 0.31),
        fill=WHITE,
        width=stroke,
    )

    image.save(ICONS_DIR / f"icon-{size}.png", format="PNG", optimize=True)


def main() -> None:
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    for size in (192, 512):
        create_icon(size)


if __name__ == "__main__":
    main()
