#!/usr/bin/env python3
"""Export brand tokens to CSS custom properties, a Remotion theme and Blender colours.

    export_tokens.py brand.tokens.json --out out/brand [--format css|remotion|blender|all]

brand.css            aliases stay as var() references
theme.ts             imports Easing from remotion
brand_colours.json   scene-linear RGBA for Blender; apply with blender_brand.py
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import colour
import tokens as brand_tokens

HEADER = "Generated from the brand token file by export_tokens.py. Edit the tokens, not this file."


def css_name(path: str) -> str:
    return "--" + re.sub(r"[^A-Za-z0-9_-]+", "-", path.replace(".$root", "").replace(".", "-"))


def _font(value) -> str:
    names = value if isinstance(value, list) else [value]
    generic = {"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui"}
    return ", ".join(n if n in generic else json.dumps(n) for n in names)


def _weight(value) -> int | float:
    return brand_tokens.WEIGHTS[value] if isinstance(value, str) else value


def _bezier(value) -> str:
    return "cubic-bezier(" + ", ".join(f"{v:g}" for v in value) + ")"


def css_value(kind: str, value) -> str | None:
    if kind == "color":
        alpha = value.get("alpha", 1)
        rgb = colour.to_hex(brand_tokens.to_srgb(value))
        return rgb if alpha >= 1 else rgb + f"{round(alpha * 255):02x}"
    if kind in ("dimension", "duration"):
        return f"{value['value']:g}{value['unit']}"
    if kind == "fontFamily":
        return _font(value)
    if kind == "fontWeight":
        return str(_weight(value))
    if kind == "number":
        return f"{value:g}"
    if kind == "cubicBezier":
        return _bezier(value)
    return None


def to_css(tokens: brand_tokens.Tokens) -> str:
    lines = [f"/* {HEADER} */", ":root {"]
    for path, (kind, value) in tokens.values.items():
        raw = tokens.raw[path][0].get("$value")
        alias = brand_tokens.ALIAS_RE.fullmatch(raw) if isinstance(raw, str) else None
        if alias:
            lines.append(f"  {css_name(path)}: var({css_name(alias.group(1))});")
        elif kind == "typography":
            for field, sub in brand_tokens.COMPOSITES["typography"].items():
                prop = re.sub(r"([A-Z])", lambda m: "-" + m.group(1).lower(), field)
                lines.append(f"  {css_name(path)}-{prop}: {css_value(sub, value[field])};")
        else:
            text = css_value(kind, value)
            if text is None:
                lines.append(f"  /* {path}: {kind} tokens are not exported */")
            else:
                lines.append(f"  {css_name(path)}: {text};")
    return "\n".join(lines + ["}"]) + "\n"


def to_remotion(tokens: brand_tokens.Tokens) -> str:
    groups: dict = {"colors": {}, "dimensions": {}, "fonts": {}, "fontWeights": {}, "numbers": {},
                    "durationsMs": {}, "beziers": {}, "typography": {}}
    for path, (kind, value) in tokens.values.items():
        if kind == "color":
            groups["colors"][path] = css_value(kind, value)
        elif kind == "dimension":
            groups["dimensions"][path] = value["value"] * (16 if value["unit"] == "rem" else 1)
        elif kind == "fontFamily":
            groups["fonts"][path] = _font(value)
        elif kind == "fontWeight":
            groups["fontWeights"][path] = _weight(value)
        elif kind == "number":
            groups["numbers"][path] = value
        elif kind == "duration":
            groups["durationsMs"][path] = value["value"] * (1000 if value["unit"] == "s" else 1)
        elif kind == "cubicBezier":
            groups["beziers"][path] = value
        elif kind == "typography":
            px = lambda d: d["value"] * (16 if d["unit"] == "rem" else 1)  # noqa: E731
            groups["typography"][path] = {
                "fontFamily": _font(value["fontFamily"]), "fontSize": px(value["fontSize"]),
                "fontWeight": _weight(value["fontWeight"]), "letterSpacing": px(value["letterSpacing"]),
                "lineHeight": value["lineHeight"]}
    lines = [f"// {HEADER}", "import {Easing} from 'remotion';", ""]
    for name, table in groups.items():
        lines.append(f"export const {name} = {json.dumps(table, indent=2)} as const;")
        lines.append("")
    lines.append(f"export const rules = {json.dumps(tokens.rules, indent=2)} as const;")
    lines += [
        "",
        "export const easing = (name: keyof typeof beziers) => {",
        "  const [x1, y1, x2, y2] = beziers[name];",
        "  return Easing.bezier(x1, y1, x2, y2);",
        "};",
        "",
        "export const frames = (name: keyof typeof durationsMs, fps: number) =>",
        "  Math.max(1, Math.round((durationsMs[name] / 1000) * fps));",
        "",
        "/** Token sizes assume a 1080 px short edge. */",
        "export const scale = (width: number, height: number) => Math.min(width, height) / 1080;",
    ]
    return "\n".join(lines) + "\n"


def to_blender(tokens: brand_tokens.Tokens) -> str:
    out = {}
    for path, (kind, value) in tokens.values.items():
        if kind != "color":
            continue
        srgb = brand_tokens.to_srgb(value)
        linear = colour.srgb_to_linear(srgb)
        out[path] = {"hex": colour.to_hex(srgb),
                     "linear": [round(float(v), 8) for v in linear] + [value.get("alpha", 1)]}
    return json.dumps({"comment": HEADER, "space": "Linear Rec.709", "colours": out}, indent=2) + "\n"


FORMATS = {"css": ("brand.css", to_css), "remotion": ("theme.ts", to_remotion),
           "blender": ("brand_colours.json", to_blender)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export brand tokens to CSS, Remotion and Blender.")
    parser.add_argument("tokens")
    parser.add_argument("--out", required=True, help="output directory")
    parser.add_argument("--format", choices=[*FORMATS, "all"], default="all")
    args = parser.parse_args(argv)
    try:
        tokens = brand_tokens.load_valid(args.tokens)
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        for name in FORMATS if args.format == "all" else [args.format]:
            filename, convert = FORMATS[name]
            (out / filename).write_text(convert(tokens), encoding="utf-8", newline="\n")
            print(out / filename)
    except (OSError, ValueError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
