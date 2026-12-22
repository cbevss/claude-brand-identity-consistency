#!/usr/bin/env python3
"""Step 1: export the tokens for Remotion and Blender and draw the logo master.

    prepare.py          writes remotion/src/theme.ts and out/{brand,public}/
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "shared"))
import make_assets  # noqa: E402

import export_tokens  # noqa: E402
import tokens as brand_tokens  # noqa: E402


def main() -> int:
    tokens = brand_tokens.load_valid(make_assets.TOKENS)
    out = HERE / "out"
    export_tokens.main([str(make_assets.TOKENS), "--out", str(out / "brand")])
    theme = (out / "brand" / "theme.ts").read_text(encoding="utf-8")
    (HERE / "remotion" / "src" / "theme.ts").write_text(theme, encoding="utf-8", newline="\n")
    (out / "public").mkdir(parents=True, exist_ok=True)
    make_assets.logo(400, make_assets.rgb8(tokens, "color.paper")).save(out / "public" / "logo.png")
    print("wrote remotion/src/theme.ts and out/public/logo.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
