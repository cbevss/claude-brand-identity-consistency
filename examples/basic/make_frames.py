#!/usr/bin/env python3
"""Two end cards: one on brand, one whose blue went through the wrong matrix.

    make_frames.py --out out
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "shared"))
import make_assets  # noqa: E402  (also puts scripts/ on sys.path)

import colour  # noqa: E402
import tokens as brand_tokens  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Write good.png and wrong_blue.png plus their mattes.")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tokens = brand_tokens.load_valid(make_assets.TOKENS)
    # What the brand colours become when BT.709 video is decoded as BT.601.
    wrong = {name: colour.to_hex(colour.hypotheses(tokens.srgb(name))[0][1])
             for name in ("color.tide", "color.ember", "color.sand")}
    for stem, overrides in (("good", {}), ("wrong_blue", wrong)):
        frame, matte, others = make_assets.layout(tokens, 960, 540, overrides=overrides)
        frame.save(out / f"{stem}.png")
        matte.save(out / f"{stem}_logo.png")
        others.save(out / f"{stem}_others.png")
    print(f"wrote 6 files to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
