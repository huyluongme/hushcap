"""Draw the hushcap icon (a caption bar: two settled lines and one tentative line).

    python packaging/make_icon.py      # needs Pillow (pip install -e ".[build]")

Writes src/hushcap/assets/hushcap.ico (Windows) and hushcap.png (Linux window icon).
"""

from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 1024  # draw large, downscale for crisp small sizes
OUT = Path(__file__).resolve().parents[1] / "src" / "hushcap" / "assets"


def draw() -> Image.Image:
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([40, 40, SIZE - 40, SIZE - 40], radius=200, fill=(17, 24, 39, 255))
    bar_h, radius, left = 110, 55, 190
    bars = [  # (y, right edge, colour): settled, settled, tentative
        (300, SIZE - 190, (255, 255, 255, 255)),
        (460, SIZE - 290, (255, 255, 255, 255)),
        (620, SIZE - 450, (148, 163, 184, 255)),
    ]
    for y, right, colour in bars:
        d.rounded_rectangle([left, y, right, y + bar_h], radius=radius, fill=colour)
    return img


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    img = draw()
    img.resize((256, 256), Image.LANCZOS).save(OUT / "hushcap.png")
    img.save(OUT / "hushcap.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"wrote {OUT / 'hushcap.ico'} and {OUT / 'hushcap.png'}")


if __name__ == "__main__":
    main()
