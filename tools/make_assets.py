"""Generate assets/logo.png and assets/amenaExim.ico (run once; results are committed)."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
    "C:/Windows/Fonts/segoeuib.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def font(size):
    for f in FONT_CANDIDATES:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def make_logo(px=1024):
    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    # vertical navy gradient inside a rounded square
    grad = Image.new("RGBA", (px, px))
    top, bottom = (39, 73, 125), (16, 32, 62)
    gd = ImageDraw.Draw(grad)
    for y in range(px):
        t = y / (px - 1)
        gd.line([(0, y), (px, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)) + (255,))
    mask = Image.new("L", (px, px), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, px - 1, px - 1), radius=int(px * 0.23), fill=255)
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)
    # accent bar
    bar_h = int(px * 0.045)
    d.rounded_rectangle((int(px * 0.30), int(px * 0.74), int(px * 0.70), int(px * 0.74) + bar_h),
                        radius=bar_h // 2, fill=(120, 170, 240, 255))
    f = font(int(px * 0.46))
    text = "aE"
    bbox = d.textbbox((0, 0), text, font=f)
    w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    d.text(((px - w) / 2 - bbox[0], px * 0.43 - h / 2 - bbox[1]), text, font=f, fill="white")
    return img


def main():
    ASSETS.mkdir(exist_ok=True)
    logo = make_logo()
    logo.resize((512, 512), Image.LANCZOS).save(ASSETS / "logo.png")
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    logo.resize((256, 256), Image.LANCZOS).save(ASSETS / "amenaExim.ico", sizes=sizes)
    print("assets written to", ASSETS)


if __name__ == "__main__":
    sys.exit(main())
