#!/usr/bin/env python3
"""Load, resolve and validate brand tokens (Design Tokens Format Module 2025.10).

The file is a standard design-token file. Rules that the standard has no type
for (clear space, minimum size, voice and so on) live under the root
"$extensions" key named by EXTENSION; aliases inside that block are resolved by
this tool, not by the standard.

Command line:
    tokens.py validate brand.tokens.json [--json]
    tokens.py resolve  brand.tokens.json
Exit code: 0 valid, 1 invalid, 2 the file cannot be read.
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path

import numpy as np

import colour

EXTENSION = "io.github.cbevss.brand"
RULES_SCHEMA = Path(__file__).resolve().parent.parent / "templates" / "brand-rules.schema.json"
TYPES = {"color", "dimension", "fontFamily", "fontWeight", "duration", "cubicBezier", "number",
         "strokeStyle", "border", "transition", "shadow", "gradient", "typography"}
WEIGHTS = {"thin": 100, "hairline": 100, "extra-light": 200, "ultra-light": 200, "light": 300,
           "normal": 400, "regular": 400, "book": 400, "medium": 500, "semi-bold": 600, "demi-bold": 600,
           "bold": 700, "extra-bold": 800, "ultra-bold": 800, "black": 900, "heavy": 900,
           "extra-black": 950, "ultra-black": 950}
STROKE_STYLES = {"solid", "dashed", "dotted", "double", "groove", "ridge", "outset", "inset"}
UNIT_RANGE_SPACES = {"srgb", "srgb-linear", "display-p3", "a98-rgb", "prophoto-rgb", "rec2020"}
COLOUR_SPACES = UNIT_RANGE_SPACES | {"hsl", "hwb", "lab", "lch", "oklab", "oklch", "xyz-d65", "xyz-d50"}
ALIAS_RE = re.compile(r"\{([^{}]+)\}")
COMPOSITES = {
    "border": {"color": "color", "width": "dimension", "style": "strokeStyle"},
    "transition": {"duration": "duration", "delay": "duration", "timingFunction": "cubicBezier"},
    "shadow": {"color": "color", "offsetX": "dimension", "offsetY": "dimension",
               "blur": "dimension", "spread": "dimension"},
    "typography": {"fontFamily": "fontFamily", "fontSize": "dimension", "fontWeight": "fontWeight",
                   "letterSpacing": "dimension", "lineHeight": "number"},
}


class TokenError(ValueError):
    pass


def is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def pointer_get(document, pointer: str):
    """RFC 6901 lookup for a '#/...' reference."""
    if not pointer.startswith("#/"):
        raise TokenError(f"only same-file references are supported: {pointer!r}")
    node = document
    for part in pointer[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        try:
            node = node[int(part)] if isinstance(node, list) else node[part]
        except (KeyError, IndexError, ValueError, TypeError):
            raise TokenError(f"reference {pointer!r} points to nothing") from None
    return node


def schema_problems(value, schema: dict, root: dict, where: str = "rules") -> list[str]:
    """Check a value against the JSON Schema keywords used by brand-rules.schema.json.

    A small subset evaluator keeps the scripts free of a jsonschema dependency; the
    tests compare it with the real library.
    """
    bad: list[str] = []
    if "$ref" in schema:
        bad += schema_problems(value, pointer_get(root, schema["$ref"]), root, where)
    kinds = {"object": lambda v: isinstance(v, dict), "array": lambda v: isinstance(v, list),
             "string": lambda v: isinstance(v, str), "boolean": lambda v: isinstance(v, bool),
             "number": is_number, "integer": lambda v: is_number(v) and v == int(v)}
    if "type" in schema and not kinds[schema["type"]](value):
        return bad + [f"{where}: must be of type {schema['type']}"]
    if "enum" in schema and value not in schema["enum"]:
        bad.append(f"{where}: {value!r} is not one of {', '.join(schema['enum'])}")
    if "pattern" in schema and isinstance(value, str) and not re.search(schema["pattern"], value):
        bad.append(f"{where}: {value!r} is not a '{{token.path}}' reference or allowed literal")
    if isinstance(value, str) and len(value) < schema.get("minLength", 0):
        bad.append(f"{where}: must not be empty")
    if is_number(value):
        if value < schema.get("minimum", value) or value > schema.get("maximum", value):
            bad.append(f"{where}: {value} is outside {schema.get('minimum', '-inf')} to {schema.get('maximum', 'inf')}")
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            bad.append(f"{where}: must be greater than {schema['exclusiveMinimum']}")
    if isinstance(value, list):
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", len(value)):
            bad.append(f"{where}: has {len(value)} item(s), needs {schema.get('minItems', 0)}"
                       + (f" to {schema['maxItems']}" if "maxItems" in schema else " or more"))
        for i, item in enumerate(value):
            bad += schema_problems(item, schema.get("items", {}), root, f"{where}[{i}]")
    if isinstance(value, dict):
        bad += [f"{where}.{key}: required" for key in schema.get("required", []) if key not in value]
        if len(value) < schema.get("minProperties", 0):
            bad.append(f"{where}: give at least one of {', '.join(schema.get('properties', {}))}")
        known, extra = schema.get("properties", {}), schema.get("additionalProperties", True)
        for key, item in value.items():
            if key in known:
                bad += schema_problems(item, known[key], root, f"{where}.{key}")
            elif extra is False:
                bad.append(f"{where}.{key}: unknown rule (known: {', '.join(known)})")
            elif isinstance(extra, dict):
                bad += schema_problems(item, extra, root, f"{where}.{key}")
    return bad


def _is_token(node: dict) -> bool:
    return "$value" in node or ("$ref" in node and "/$value" in node["$ref"])


def _merge(base: dict, local: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in local.items():
        both_groups = (isinstance(value, dict) and isinstance(out.get(key), dict)
                       and not key.startswith("$") and not _is_token(value) and not _is_token(out[key]))
        out[key] = _merge(out[key], value) if both_groups else copy.deepcopy(value)
    return out


class Tokens:
    """A parsed token file. `values` maps dotted paths to (type, resolved value)."""

    def __init__(self, document: dict):
        if not isinstance(document, dict):
            raise TokenError("the file must hold a JSON object")
        self.document = document
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.raw: dict[str, tuple[dict, str | None]] = {}
        self.values: dict[str, tuple[str, object]] = {}
        self._walk(self._expand(document, (), ()), (), None)
        for path in list(self.raw):
            try:
                self._resolve(path, ())
            except TokenError as problem:
                self.errors.append(f"{path}: {problem}")
        for path, (kind, value) in self.values.items():
            self._check(path, kind, value)
        self.rules = self._rules()

    # -- structure ---------------------------------------------------------
    def _expand(self, node: dict, path: tuple, seen: tuple) -> dict:
        """Apply group $extends (and its $ref equivalent) depth first."""
        target = node.get("$extends")
        if target is None and "$ref" in node and not _is_token(node):
            target = node["$ref"]
        if target is not None:
            label = ".".join(path) or "root"
            pointer = target
            if match := ALIAS_RE.fullmatch(str(target)):
                pointer = "#/" + match.group(1).replace(".", "/")
            if pointer in seen:
                self.errors.append(f"{label}: circular group extension through {target}")
                return {k: v for k, v in node.items() if k not in ("$extends", "$ref")}
            try:
                base = pointer_get(self.document, pointer)
                if not isinstance(base, dict) or _is_token(base):
                    raise TokenError(f"$extends must target a group, not {target!r}")
                inside = "#/" + "/".join(path)
                if path and (inside == pointer or inside.startswith(pointer + "/")):
                    raise TokenError(f"circular group extension through {target}")
                base = self._expand(base, tuple(pointer[2:].split("/")), seen + (pointer,))
                node = _merge(base, {k: v for k, v in node.items() if k not in ("$extends", "$ref")})
            except TokenError as problem:
                self.errors.append(f"{label}: {problem}")
                node = {k: v for k, v in node.items() if k not in ("$extends", "$ref")}
        return {k: (self._expand(v, path + (k,), seen)
                    if isinstance(v, dict) and (not k.startswith("$") or k == "$root") and not _is_token(v) else v)
                for k, v in node.items()}

    def _walk(self, node: dict, path: tuple, inherited: str | None) -> None:
        inherited = node.get("$type", inherited)
        for name, child in node.items():
            if name.startswith("$") and name != "$root":
                continue
            here = path + (name,)
            label = ".".join(here)
            if any(c in name for c in "{}."):
                self.errors.append(f"{label}: names must not contain braces or full stops")
            if not isinstance(child, dict):
                self.errors.append(f"{label}: expected a token or group object")
            elif _is_token(child):
                extra = [k for k in child if not k.startswith("$")]
                if extra:
                    self.errors.append(f"{label}: an object cannot be both token and group (has {extra})")
                self.raw[label] = (child, inherited)
            else:
                self._walk(child, here, inherited)

    # -- resolution --------------------------------------------------------
    def _resolve(self, path: str, stack: tuple) -> tuple[str, object]:
        if path in self.values:
            return self.values[path]
        if path in stack:
            raise TokenError("circular reference: " + " -> ".join(stack + (path,)))
        if path not in self.raw:
            raise TokenError(f"reference to missing token {{{path}}}")
        node, inherited = self.raw[path]
        stack = stack + (path,)
        raw = node["$value"] if "$value" in node else {"$ref": node["$ref"]}
        kind = node.get("$type")
        if kind is None:
            target = None
            if isinstance(raw, str) and (m := ALIAS_RE.fullmatch(raw)):
                target = m.group(1)
            elif isinstance(raw, dict) and set(raw) == {"$ref"} and raw["$ref"].endswith("/$value"):
                target = ".".join(raw["$ref"][2:].split("/")[:-1])
            kind = self._resolve(target, stack)[0] if target else inherited
        if kind is None:
            raise TokenError("no $type on the token, its reference or a parent group")
        value = self._deref(raw, stack)
        self.values[path] = (kind, value)
        return kind, value

    def _deref(self, value, stack: tuple):
        if isinstance(value, str) and (m := ALIAS_RE.fullmatch(value)):
            return self._resolve(m.group(1), stack)[1]
        if isinstance(value, dict):
            if set(value) == {"$ref"}:
                pointer = value["$ref"]
                if pointer in stack:
                    raise TokenError(f"circular reference through {pointer}")
                parts = pointer[2:].split("/")
                if parts[-1] == "$value":
                    return self._resolve(".".join(parts[:-1]), stack)[1]
                try:
                    found = pointer_get(self.document, pointer)
                except TokenError:
                    # The token may exist only through $extends or an alias: look inside its resolved value.
                    if "$value" not in parts:
                        raise
                    cut = parts.index("$value")
                    owner = ".".join(p.replace("~1", "/").replace("~0", "~") for p in parts[:cut])
                    return pointer_get(self._resolve(owner, stack)[1], "#/" + "/".join(parts[cut + 1:]))
                return self._deref(found, stack + (pointer,))
            return {k: self._deref(v, stack) for k, v in value.items()}
        if isinstance(value, list):
            return [self._deref(v, stack) for v in value]
        return value

    # -- value checks ------------------------------------------------------
    def _check(self, path: str, kind: str, value) -> None:
        if kind not in TYPES:
            self.errors.append(f"{path}: unknown $type {kind!r}")
            return
        for problem in check_value(kind, value):
            self.errors.append(f"{path}: {problem}")
        if kind == "color" and not check_value(kind, value):
            try:
                computed = to_srgb(value)
                excess = float(np.abs(to_srgb(value, clip=False) - computed).max())
            except TokenError:
                return
            if excess > 0.005:
                self.warnings.append(f"{path}: outside the sRGB gamut; exports and checks use the clipped "
                                     f"{colour.to_hex(computed)}")
                return
            if "hex" not in value or "none" in value["components"]:
                return
            drift = float(colour.ciede2000(colour.srgb_to_lab(computed),
                                           colour.rgb8_to_lab(colour.parse_hex(value["hex"]))))
            if drift > 1.0:
                self.warnings.append(f"{path}: hex fallback {value['hex']} differs from components "
                                     f"({colour.to_hex(computed)}) by dE00 {drift:.1f}; components win")

    # -- lookups -----------------------------------------------------------
    def lookup(self, reference: str, kind: str | None = None):
        """Resolved value for 'a.b' or '{a.b}', optionally requiring a type."""
        path = reference[1:-1] if reference.startswith("{") else reference
        if path not in self.values:
            raise TokenError(f"no token {path!r}")
        found, value = self.values[path]
        if kind and found != kind:
            raise TokenError(f"{path} is a {found} token, expected {kind}")
        return value

    def srgb(self, reference: str) -> np.ndarray:
        """A colour token or literal '#rrggbb' as encoded sRGB in 0..1."""
        if reference.startswith("#"):
            return np.array(colour.parse_hex(reference)) / 255
        return to_srgb(self.lookup(reference, "color"))

    def colours(self) -> dict[str, np.ndarray]:
        out = {}
        for path, (kind, value) in self.values.items():
            if kind == "color":
                try:
                    out[path] = to_srgb(value)
                except TokenError as problem:
                    self.warnings.append(f"{path}: {problem}")
        return out

    # -- brand rules -------------------------------------------------------
    def _rules(self) -> dict:
        rules = self.document.get("$extensions", {}).get(EXTENSION)
        if rules is None:
            self.warnings.append(f"no $extensions['{EXTENSION}'] block: brand rules cannot be checked")
            return {}
        if not isinstance(rules, dict):
            self.errors.append("brand rules block must be an object")
            return {}
        schema = json.loads(RULES_SCHEMA.read_text(encoding="utf-8"))
        problems = schema_problems(rules, schema, schema)
        self.errors += problems
        if not problems:
            self._check_rules(rules)
        return rules

    def _colour_ref(self, where: str, reference):
        try:
            return self.srgb(reference)
        except (TokenError, ValueError, AttributeError) as problem:
            self.errors.append(f"rules.{where}: {problem}")
            return None

    def _check_rules(self, rules: dict) -> None:
        """Checks a schema cannot express: references, contrast and relations between fields."""
        palette = rules["palette"]
        for i, ref in enumerate(palette.get("colours", [])):
            self._colour_ref(f"palette.colours[{i}]", ref)
        for i, pair in enumerate(palette.get("mixes", [])):
            for ref in pair:
                self._colour_ref(f"palette.mixes[{i}]", ref)
        listed = {ref.strip("{}") for ref in palette["colours"]}
        for key in palette.get("maxShare", {}):
            if key.strip("{}") not in listed:
                self.errors.append(f"rules.palette.maxShare: {key} is not in palette.colours, so its limit "
                                   "would never apply")
        if palette.get("tolerance", 2.0) > palette.get("warn", 5.0):
            self.errors.append("rules.palette: tolerance must not exceed warn")
        for i, pair in enumerate(rules.get("contrastPairs", [])):
            fg = self._colour_ref(f"contrastPairs[{i}].foreground", pair.get("foreground", ""))
            bg = self._colour_ref(f"contrastPairs[{i}].background", pair.get("background", ""))
            if fg is not None and bg is not None:
                ratio = colour.contrast_ratio(fg, bg)
                if ratio < pair.get("min", 4.5):
                    self.errors.append(f"rules.contrastPairs[{i}]: {pair['foreground']} on {pair['background']} "
                                       f"is {ratio:.2f}:1, below {pair.get('min', 4.5)}:1")
        logo = rules.get("logo")
        if logo is not None:
            for i, ref in enumerate(logo.get("colours", [])):
                self._colour_ref(f"logo.colours[{i}]", ref)
        hold = rules.get("consistency", {}).get("endCardSeconds")
        if hold and hold["min"] > hold["max"]:
            self.errors.append("rules.consistency.endCardSeconds: min must not exceed max")
        motion = rules.get("motion", {})
        for group, kind in (("durations", "duration"), ("easings", "cubicBezier")):
            for ref in motion.get(group, []):
                try:
                    self.lookup(ref, kind)
                except TokenError as problem:
                    self.errors.append(f"rules.motion.{group}: {problem}")


def check_value(kind: str, value) -> list[str]:
    """Problems with a resolved value of one of the standard types."""
    bad: list[str] = []
    if kind == "color":
        if not isinstance(value, dict) or "colorSpace" not in value or "components" not in value:
            return ["a colour is an object with colorSpace and components (a bare hex string is not valid)"]
        space, parts = value["colorSpace"], value["components"]
        if space not in COLOUR_SPACES:
            bad.append(f"unknown colorSpace {space!r}")
        if not isinstance(parts, list) or len(parts) != 3 or not all(p == "none" or is_number(p) for p in parts):
            bad.append("components must be three numbers or 'none'")
        elif space in UNIT_RANGE_SPACES and any(p != "none" and not 0 <= p <= 1 for p in parts):
            bad.append(f"{space} components run from 0 to 1, not 0 to 255")
        if "alpha" in value and not (is_number(value["alpha"]) and 0 <= value["alpha"] <= 1):
            bad.append("alpha must be 0 to 1")
        if "hex" in value and not re.fullmatch(r"#[0-9a-fA-F]{6}", str(value["hex"])):
            bad.append("hex must be a 6 digit '#rrggbb' string")
    elif kind in ("dimension", "duration"):
        units = ("px", "rem") if kind == "dimension" else ("ms", "s")
        if not (isinstance(value, dict) and is_number(value.get("value")) and value.get("unit") in units):
            bad.append(f"a {kind} is {{value: number, unit: {' or '.join(units)}}}")
    elif kind == "fontFamily":
        names = value if isinstance(value, list) else [value]
        if not names or not all(isinstance(n, str) and n for n in names):
            bad.append("fontFamily is a name or a list of names")
    elif kind == "fontWeight":
        if not (value in WEIGHTS if isinstance(value, str) else is_number(value) and 1 <= value <= 1000):
            bad.append("fontWeight is 1 to 1000 or a standard weight name")
    elif kind == "cubicBezier":
        if not (isinstance(value, list) and len(value) == 4 and all(is_number(v) for v in value)):
            bad.append("cubicBezier is four numbers")
        elif not (0 <= value[0] <= 1 and 0 <= value[2] <= 1):
            bad.append("cubicBezier x values must lie in 0 to 1")
    elif kind == "number":
        if not is_number(value):
            bad.append("number must be a JSON number")
    elif kind == "strokeStyle":
        if isinstance(value, str):
            if value not in STROKE_STYLES:
                bad.append(f"unknown stroke style {value!r}")
        elif not (isinstance(value, dict) and value.get("lineCap") in ("round", "butt", "square")
                  and isinstance(value.get("dashArray"), list)):
            bad.append("strokeStyle object needs dashArray and lineCap")
        else:
            bad += [p for d in value["dashArray"] for p in check_value("dimension", d)]
    elif kind == "gradient":
        if not isinstance(value, list):
            return ["gradient is a list of stops"]
        flat = [s for item in value for s in (item if isinstance(item, list) else [item])]
        for stop in flat:
            if not isinstance(stop, dict) or "color" not in stop or not is_number(stop.get("position")):
                bad.append("each gradient stop needs color and position")
            else:
                bad += check_value("color", stop["color"])
    elif kind in COMPOSITES:
        items = value if kind == "shadow" and isinstance(value, list) else [value]
        for item in items:
            if not isinstance(item, dict):
                bad.append(f"{kind} must be an object")
                continue
            for field, sub in COMPOSITES[kind].items():
                if field not in item:
                    bad.append(f"{kind} is missing {field}")
                else:
                    bad += [f"{field}: {p}" for p in check_value(sub, item[field])]
    return bad


def to_srgb(value: dict, clip: bool = True) -> np.ndarray:
    """A DTCG colour value as encoded sRGB, clipped to 0..1 unless clip is False."""
    encoded = _encode_srgb(value)
    return np.clip(encoded, 0, 1) if clip else encoded


def _encode_srgb(value: dict) -> np.ndarray:
    space = value["colorSpace"]
    c = np.array([0.0 if p == "none" else float(p) for p in value["components"]])
    if space == "srgb":
        return c
    if space == "srgb-linear":
        return colour.linear_to_srgb(c)
    if space == "display-p3":
        xyz = colour.P3_TO_XYZ @ colour.srgb_to_linear(c)
    elif space == "xyz-d65":
        xyz = c
    elif space == "xyz-d50":
        xyz = colour.D50_TO_D65 @ c
    elif space in ("lab", "lch"):
        if space == "lch":
            c = np.array([c[0], c[1] * np.cos(np.radians(c[2])), c[1] * np.sin(np.radians(c[2]))])
        xyz = colour.lab_d50_to_xyz_d65(c)
    elif space in ("oklab", "oklch"):
        if space == "oklch":
            c = np.array([c[0], c[1] * np.cos(np.radians(c[2])), c[1] * np.sin(np.radians(c[2]))])
        lms = np.array([[1.0, 0.3963377773761749, 0.2158037573099136],
                        [1.0, -0.1055613458156586, -0.0638541728258133],
                        [1.0, -0.0894841775298119, -1.2914855480194092]]) @ c
        linear = np.array([[4.0767416621, -3.3077115913, 0.2309699292],
                           [-1.2684380046, 2.6097574011, -0.3413193965],
                           [-0.0041960863, -0.7034186147, 1.7076147010]]) @ (lms ** 3)
        return colour.linear_to_srgb(linear)
    elif space in ("hsl", "hwb"):
        import colorsys
        h = c[0] / 360
        if space == "hsl":
            return np.array(colorsys.hls_to_rgb(h, c[2] / 100, c[1] / 100))
        white, black = c[1] / 100, c[2] / 100
        if white + black >= 1:
            return np.full(3, white / (white + black))
        return np.array(colorsys.hsv_to_rgb(h, 1, 1)) * (1 - white - black) + white
    else:
        raise TokenError(f"conversion from {space} is not implemented; add an sRGB token for checking")
    return colour.linear_to_srgb(colour.XYZ_TO_SRGB @ xyz)


def load(path) -> Tokens:
    return Tokens(json.loads(Path(path).read_text(encoding="utf-8-sig")))


def load_valid(path) -> Tokens:
    tokens = load(path)
    if tokens.errors:
        raise TokenError("invalid token file:\n  " + "\n  ".join(tokens.errors))
    return tokens


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate or resolve a DTCG brand token file.")
    parser.add_argument("command", choices=["validate", "resolve"])
    parser.add_argument("file")
    parser.add_argument("--json", action="store_true", help="machine-readable validation report")
    args = parser.parse_args(argv)
    try:
        tokens = load(args.file)
    except (OSError, ValueError) as problem:
        print(f"error: {args.file}: {problem}", file=sys.stderr)
        return 2
    if args.command == "resolve":
        print(json.dumps({p: {"type": k, "value": v} for p, (k, v) in sorted(tokens.values.items())}, indent=2))
    elif args.json:
        print(json.dumps({"ok": not tokens.errors, "tokens": len(tokens.values),
                          "errors": tokens.errors, "warnings": tokens.warnings}, indent=2))
    else:
        for line in tokens.errors:
            print("ERROR ", line)
        for line in tokens.warnings:
            print("warn  ", line)
        print(f"{len(tokens.values)} tokens, {len(tokens.errors)} error(s), {len(tokens.warnings)} warning(s)")
    return 1 if tokens.errors else 0


if __name__ == "__main__":
    sys.exit(main())
