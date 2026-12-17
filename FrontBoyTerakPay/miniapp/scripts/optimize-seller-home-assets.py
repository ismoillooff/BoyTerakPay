"""Resize image-generation masters to responsive WebP, preserving real alpha.

Usage: python scripts/optimize-seller-home-assets.py success.png due.png calendar.png stall.png
Requires Pillow. Does not regenerate, recolor or remove image backgrounds.
"""

import sys
from pathlib import Path

from PIL import Image

OUTPUT = Path(__file__).resolve().parents[1] / "src/assets/seller/home"
ASSETS = (
    ("seller-home-payment-success", (400, 800)),
    ("seller-home-payment-due", (400, 800)),
    ("seller-home-reminder-calendar", (300, 600)),
    ("seller-home-market-stall", (400, 800)),
)


def main():
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for source, (name, widths) in zip(sys.argv[1:], ASSETS, strict=True):
        with Image.open(source) as image:
            if "A" not in image.getbands() or image.getchannel("A").getextrema()[0] != 0:
                raise SystemExit(f"Real transparency missing: {source}")
            for width in widths:
                target = OUTPUT / f"{name}{'-2x' if width == widths[1] else ''}.webp"
                if target.exists():
                    raise SystemExit(f"Refusing to overwrite existing asset: {target}")
                height = round(image.height * width / image.width)
                resized = image.resize((width, height), Image.Resampling.LANCZOS)
                resized.save(target, "WEBP", quality=84, method=6)
                print(f"{target.name}: {width}x{height}, {target.stat().st_size} bytes")


if __name__ == "__main__":
    main()
