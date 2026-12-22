#!/usr/bin/env python3
"""Procedural artwork for the fictional brand Nimbrel: logo master and test layouts.

The logo is drawn from line segments, so no font or image file is needed. Its
alpha bounding box is exactly four times as wide as it is tall.

    make_assets.py --out out/assets
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import tokens as brand_tokens  # noqa: E402
import colour  # noqa: E402

TOKENS = Path(__file__).resolve().parents[2] / "templates" / "brand.tokens.json"

# Letterforms on a 0..1 box: each letter is a list of polylines.
LETTERS = {
    "N": [[(0, 1), (0, 0), (1, 1), (1, 0)]],
    "I": [[(0.5, 0), (0.5, 1)]],
    "M": [[(0, 1), (0, 0), (0.5, 0.6), (1, 0), (1, 1)]],
    "B": [[(0, 0), (0, 1), (0.75, 1), (1, 0.82), (1, 0.66), (0.75, 0.5), (0, 0.5)],
          [(0, 0), (0.7, 0), (0.92, 0.16), (0.92, 0.34), (0.7, 0.5)]],
    "R": [[(0, 1), (0, 0), (0.75, 0), (1, 0.18), (1, 0.34), (0.75, 0.52), (0, 0.52)], [(0.5, 0.52), (1, 1)]],
    "E": [[(1, 0), (0, 0), (0, 1), (1, 1)], [(0, 0.5), (0.75, 0.5)]],
    "L": [[(0, 0), (0, 1), (1, 1)]],
}


def rgb8(tokens, name: str) -> tuple[int, int, int]:
    return colour.parse_hex(colour.to_hex(tokens.srgb(name)))


def logo(height: int, fill: tuple[int, int, int]) -> Image.Image:
    """RGBA logo, 4 * height by height."""
    ss = 4
    h = height * ss
    mask = Image.new("L", (4 * h, h), 0)
    draw = ImageDraw.Draw(mask)
    # Symbol: a ring with a lamp flame, filling the left square.
    draw.ellipse([0, 0, h - 1, h - 1], fill=255)
    inset = h * 0.12
    draw.ellipse([inset, inset, h - 1 - inset, h - 1 - inset], fill=0)
    draw.polygon([(h * 0.5, h * 0.22), (h * 0.68, h * 0.58), (h * 0.5, h * 0.74), (h * 0.32, h * 0.58)], fill=255)
    # Wordmark: seven letters ending exactly on the right edge.
    stroke = h * 0.075
    start, end = h * 1.3, 4 * h - 1
    advance = (end - start) / 6.72
    width, top, bottom = advance * 0.72, h * 0.27, h * 0.73
    for i, letter in enumerate("NIMBREL"):
        x0 = start + i * advance + stroke / 2
        span_x, span_y = width - stroke, bottom - top - stroke
        for line in LETTERS[letter]:
            points = [(x0 + px * span_x, top + stroke / 2 + py * span_y) for px, py in line]
            draw.line(points, fill=255, width=round(stroke), joint="curve")
            for x, y in (points[0], points[-1]):
                draw.rectangle([x - stroke / 2, y - stroke / 2, x + stroke / 2 - 1, y + stroke / 2 - 1], fill=255)
    image = Image.new("RGBA", (4 * height, height), fill + (0,))
    image.putalpha(mask.resize(image.size, Image.LANCZOS))
    return image


def layout(tokens, width: int, height: int, background: str = "color.ink", logo_fraction: float = 0.09,
           logo_centre: tuple[float, float] = (0.5, 0.84), headline: str | None = "Light that waits up",
           accent: str | None = "color.ember", overrides: dict | None = None,
           intruder: str | None = None) -> tuple[Image.Image, Image.Image, Image.Image]:
    """A flat end card and its two mattes: (frame, logo matte, other-layer matte).

    `overrides` maps a token path to a hex value, to plant colour faults.
    `intruder` puts a line of text directly under the logo.
    """
    overrides = overrides or {}
    pick = lambda name: colour.parse_hex(overrides[name]) if name in overrides else rgb8(tokens, name)  # noqa: E731
    short = min(width, height)
    frame = Image.new("RGB", (width, height), pick(background))
    others = Image.new("L", (width, height), 0)
    draw, other = ImageDraw.Draw(frame), ImageDraw.Draw(others)

    def box(rect, name):
        draw.rectangle(rect, fill=pick(name))
        other.rectangle(rect, fill=255)

    def text(centre, string, size, name):
        font = ImageFont.load_default(size)
        draw.text(centre, string, font=font, fill=pick(name), anchor="mm")
        other.text(centre, string, font=font, fill=255, anchor="mm")

    # A lamp: shade, stem and foot in brand colours.
    cx, top, unit = width / 2, height * 0.13, short * 0.26
    draw.polygon([(cx - unit * 0.32, top), (cx + unit * 0.32, top), (cx + unit * 0.6, top + unit * 0.55),
                  (cx - unit * 0.6, top + unit * 0.55)], fill=pick("color.tide"))
    other.polygon([(cx - unit * 0.32, top), (cx + unit * 0.32, top), (cx + unit * 0.6, top + unit * 0.55),
                   (cx - unit * 0.6, top + unit * 0.55)], fill=255)
    box([cx - unit * 0.05, top + unit * 0.55, cx + unit * 0.05, top + unit * 1.15], "color.sand")
    box([cx - unit * 0.35, top + unit * 1.15, cx + unit * 0.35, top + unit * 1.28], "color.sand")
    if headline:
        text((cx, height * 0.62), headline, round(short * 0.065), "color.paper")
    if accent:
        box([cx - short * 0.09, height * 0.69, cx + short * 0.09, height * 0.69 + short * 0.012], accent)
    logo_height = round(short * logo_fraction)
    mark = logo(logo_height, pick("color.paper"))
    left = round(width * logo_centre[0] - mark.width / 2)
    topy = round(height * logo_centre[1] - mark.height / 2)
    frame.paste(mark, (left, topy), mark)
    matte = Image.new("L", (width, height), 0)
    matte.paste(mark.getchannel("A"), (left, topy))
    if intruder:
        size = round(short * 0.035)
        text((cx, topy + logo_height + size * 0.75), intruder, size, "color.sand")
    return frame, matte, others


def main() -> int:
    parser = argparse.ArgumentParser(description="Write the Nimbrel logo master.")
    parser.add_argument("--out", required=True)
    parser.add_argument("--height", type=int, default=400, help="logo height in pixels")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tokens = brand_tokens.load_valid(TOKENS)
    logo(args.height, rgb8(tokens, "color.paper")).save(out / "logo.png")
    logo(args.height, rgb8(tokens, "color.ink")).save(out / "logo_ink.png")
    print(f"wrote {out / 'logo.png'} and {out / 'logo_ink.png'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
