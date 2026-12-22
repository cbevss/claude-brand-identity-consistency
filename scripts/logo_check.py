#!/usr/bin/env python3
"""Check logo size, clear space, safe margin, proportion, colour and contrast.

The logo is located in one of three ways, most reliable first:
  --matte     a render of the logo layer alone (alpha or white on black)
  --box       x,y,w,h in pixels from your layout or composition code
  --template  the logo master with alpha, searched for by normalised correlation
Other elements are tested against the clear-space zone exactly when you give
--others (a matte of every other layer) or --other-box; without them they are
estimated from the frame and the result says so.

    logo_check.py frame.png --tokens brand.tokens.json --matte logo_matte.png
    logo_check.py frame.png --tokens brand.tokens.json --template logo.png

Exit code: 0 pass, 1 fail, 2 bad input.
"""
from __future__ import annotations

import argparse
import json
import sys

import numpy as np

import colour
import frames
import tokens as brand_tokens

MATCH_THRESHOLD = 0.6


def bbox(mask: np.ndarray) -> tuple[int, int, int, int]:
    """(x, y, width, height) of the true pixels."""
    rows, cols = np.flatnonzero(mask.any(axis=1)), np.flatnonzero(mask.any(axis=0))
    if not len(rows):
        raise ValueError("the matte is empty: no logo pixels")
    return int(cols[0]), int(rows[0]), int(cols[-1] - cols[0] + 1), int(rows[-1] - rows[0] + 1)


# --- template search ------------------------------------------------------

def _fast_len(n: int) -> int:
    while True:
        m = n
        for p in (2, 3, 5):
            while m % p == 0:
                m //= p
        if m == 1:
            return n
        n += 1


class _Correlator:
    """Normalised cross-correlation of many templates against one image."""

    def __init__(self, image: np.ndarray):
        self.h, self.w = image.shape
        self.shape = (_fast_len(self.h), _fast_len(self.w))
        self.spectrum = np.fft.rfft2(image, self.shape)
        self.sum = np.pad(image, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        self.square = np.pad(image * image, ((1, 0), (1, 0))).cumsum(0).cumsum(1)

    def match(self, template: np.ndarray) -> tuple[float, int, int]:
        """(score in 0..1, x, y). The sign is dropped so reversed logos still match."""
        th, tw = template.shape
        if th > self.h or tw > self.w:
            return 0.0, 0, 0
        t = template - template.mean()
        norm = np.sqrt((t * t).sum())
        if norm == 0:
            return 0.0, 0, 0
        corr = np.fft.irfft2(self.spectrum * np.conj(np.fft.rfft2(t, self.shape)), self.shape)
        corr = corr[:self.h - th + 1, :self.w - tw + 1]
        window = lambda s: s[th:, tw:] - s[:-th, tw:] - s[th:, :-tw] + s[:-th, :-tw]  # noqa: E731
        total = window(self.sum)
        energy = np.maximum(window(self.square) - total * total / (th * tw), 0)
        flat = energy < th * tw * 1e-4
        score = np.where(flat, 0.0, np.abs(corr) / (np.sqrt(np.where(flat, 1.0, energy)) * norm))
        y, x = np.unravel_index(int(score.argmax()), score.shape)
        return float(score[y, x]), int(x), int(y)


def _resize(array: np.ndarray, width: int, height: int) -> np.ndarray:
    Image = frames.pillow()
    image = Image.fromarray(array.astype(np.float32), mode="F")
    return np.asarray(image.resize((max(width, 1), max(height, 1)), Image.LANCZOS), dtype=np.float64).clip(0, 1)


def locate(rgb: np.ndarray, template: np.ndarray, min_height: int = 16) -> dict:
    """Find the logo master (coverage array) in a frame: box, score and stretch."""
    x, y, w, h = bbox(template > 0.02)
    master = template[y:y + h, x:x + w].astype(np.float64)
    grey = rgb.astype(np.float64) @ np.array([0.2126, 0.7152, 0.0722]) / 255
    frame_h, frame_w = grey.shape
    # Coarse pass on a smaller copy, but never so small that the logo vanishes.
    factor = min(1.0, max(640 / max(frame_w, frame_h), 14 / min_height))
    small = _resize(grey, round(frame_w * factor), round(frame_h * factor))
    search = _Correlator(small)
    coarse = []
    height = max(10.0, min_height * factor)
    while height <= small.shape[0] * 0.8 and height * w / h <= small.shape[1]:
        th, tw = round(height), round(height * w / h)
        score, mx, my = search.match(_resize(master, tw, th))
        coarse.append((score, mx / factor, my / factor, th / factor))
        height *= 1.05
    if not coarse:
        raise ValueError("the frame is too small for this template")
    best = (0.0, 0, 0, 1, 1)
    for _, cx, cy, ch in sorted(coarse, reverse=True)[:3]:
        pad = int(ch * 0.4) + 4
        left, top = max(int(cx) - pad, 0), max(int(cy) - pad, 0)
        crop = grey[top:int(cy + ch) + pad, left:int(cx + ch * w / h) + pad]
        fine = _Correlator(crop)
        for th in range(max(int(ch * 0.94) - 1, 8), int(ch * 1.06) + 2):
            for stretch in (0.94, 0.96, 0.98, 1.0, 1.02, 1.04, 1.06):
                tw = round(th * w / h * stretch)
                score, mx, my = fine.match(_resize(master, tw, th))
                if score > best[0]:
                    best = (score, left + mx, top + my, tw, th)
    score, bx, by, tw, th = best
    coverage = np.zeros(grey.shape, dtype=np.float32)
    coverage[by:by + th, bx:bx + tw] = _resize(master, tw, th)
    return {"box": [bx, by, tw, th], "score": round(score, 3), "coverage": coverage}


# --- checks ----------------------------------------------------------------

def _background(rgb: np.ndarray, zone, box) -> np.ndarray:
    """Smooth background of the clear zone: a robust plane per channel."""
    x0, y0, x1, y1 = zone
    bx, by, bw, bh = box
    patch = rgb[y0:y1, x0:x1].astype(np.float64)
    yy, xx = np.mgrid[y0:y1, x0:x1]
    outside = ~((xx >= bx - 2) & (xx < bx + bw + 2) & (yy >= by - 2) & (yy < by + bh + 2))
    design = np.stack([np.ones(xx.shape), (xx - x0) / max(x1 - x0, 1), (yy - y0) / max(y1 - y0, 1)], axis=-1)
    use = outside.copy()
    # Start from pixels close to the zone's median colour so an intruder cannot steer the fit.
    median = np.median(patch[outside], axis=0) if outside.any() else np.median(patch.reshape(-1, 3), axis=0)
    close = np.abs(patch - median).max(axis=2) < 40
    if (use & close).sum() > 50:
        use &= close
    plane = np.broadcast_to(median, patch.shape).copy()
    for _ in range(3):
        if use.sum() < 10:
            break
        weights = np.linalg.lstsq(design[use], patch[use], rcond=None)[0]
        plane = design @ weights
        use = outside & (np.abs(patch - plane).max(axis=2) < 10)
    return np.clip(plane, 0, 255)


def check(rgb: np.ndarray, tokens: brand_tokens.Tokens, box=None, coverage: np.ndarray | None = None,
          others: np.ndarray | None = None, other_boxes=(), viewport_width: float | None = None) -> dict:
    """Run every logo rule. Give `coverage` (0..1, frame sized) or `box`."""
    rules = tokens.rules.get("logo")
    if not rules:
        raise brand_tokens.TokenError("the token file has no logo rules")
    height_px, width_px = rgb.shape[:2]
    if coverage is not None:
        if coverage.shape != rgb.shape[:2]:
            raise ValueError("the logo matte must be the same size as the frame")
        box = bbox(coverage > 0.5)
    if box is None:
        raise ValueError("give a matte, a box or a template")
    x, y, w, h = (int(round(v)) for v in box)
    if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > width_px or y + h > height_px:
        raise ValueError(f"logo box {x},{y},{w},{h} does not fit a {width_px}x{height_px} frame")
    checks: list[dict] = []

    def add(name, ok, value, limit, note=""):
        checks.append({"check": name, "pass": bool(ok), "value": value, "limit": limit, **({"note": note} if note else {})})

    short = min(width_px, height_px)
    floor = rules["minHeight"]
    need = max(floor.get("pixels", 0), floor.get("ofShortEdge", 0) * short)
    note = f"about {h * viewport_width / width_px:.0f} pt on a {viewport_width:g} pt wide display" if viewport_width else ""
    add("minimum height (px)", h >= need - 0.5, h, round(need, 1), note)

    clear = rules["clearSpace"]["ofLogoHeight"] * h
    edge = min(x, y, width_px - x - w, height_px - y - h)
    add("clear space to frame edge (px)", edge >= clear - 0.5, edge, round(clear, 1))
    margin = rules.get("safeMargin", 0.05)
    inside = min(x / width_px, y / height_px, 1 - (x + w) / width_px, 1 - (y + h) / height_px)
    add("safe margin (fraction)", inside >= margin - 1e-3, round(inside, 4), margin)
    ratio = w / h
    error = ratio / rules["aspectRatio"] - 1
    # One pixel of rounding on the short side is not distortion.
    allowed = rules.get("aspectTolerance", 0.02) + 1.0 / h
    add("proportion error", abs(error) <= allowed, round(float(error), 4), round(float(allowed), 4))
    cx, cy = (x + w / 2) / width_px, (y + h / 2) / height_px
    column = "left" if cx < 0.4 else "right" if cx > 0.6 else "centre"
    row = "top" if cy < 1 / 3 else "bottom" if cy > 2 / 3 else "centre"
    position = "centre" if row == column == "centre" else f"{row}-{column}"
    if rules.get("positions"):
        add("position", position in rules["positions"], position, rules["positions"])

    x0, y0 = max(int(np.floor(x - clear)), 0), max(int(np.floor(y - clear)), 0)
    x1, y1 = min(int(np.ceil(x + w + clear)), width_px), min(int(np.ceil(y + h + clear)), height_px)
    background = _background(rgb, (x0, y0, x1, y1), (x, y, w, h))
    patch = rgb[y0:y1, x0:x1]
    deviation = colour.ciede2000(colour.rgb8_to_lab(patch), colour.rgb8_to_lab(background))
    logo_area = np.zeros(deviation.shape, dtype=bool)
    logo_area[max(y - y0 - 2, 0):y - y0 + h + 2, max(x - x0 - 2, 0):x - x0 + w + 2] = True
    hits = [b["name"] for b in other_boxes
            if b["box"][0] < x + w + clear and b["box"][0] + b["box"][2] > x - clear
            and b["box"][1] < y + h + clear and b["box"][1] + b["box"][3] > y - clear]
    if others is not None:
        count = int((others[y0:y1, x0:x1] > 0.1).sum())
        add("other layers in clear space (px)", count == 0 and not hits, count, 0, ", ".join(hits))
    elif other_boxes:
        add("elements in clear space", not hits, hits, [])
    else:
        intruding = (deviation > 8) & ~logo_area
        share = float(intruding.sum() / max((~logo_area).sum(), 1))
        add("clear zone disturbed (fraction, estimated)", share <= 0.005, round(share, 4), 0.005,
            "from the frame alone; a matte of the other layers gives a definite answer")

    inner = deviation[y - y0:y - y0 + h, x - x0:x - x0 + w]
    if coverage is not None:
        core = coverage[y:y + h, x:x + w] > 0.98
    else:
        core = inner > max(8.0, 0.5 * float(inner.max()))
    if core.sum() >= 10:
        logo_pixels = rgb[y:y + h, x:x + w][core]
        median = np.median(logo_pixels, axis=0)
        behind = background[y - y0:y - y0 + h, x - x0:x - x0 + w].reshape(-1, 3)
        # Real pixels behind the box are hidden by the logo, so sample the visible surround as well.
        ring = patch[~logo_area]
        samples = np.concatenate([behind, ring]) if len(ring) else behind
        lum = colour.srgb_to_linear(samples / 255) @ np.array([0.2126, 0.7152, 0.0722])
        own = colour.relative_luminance(median / 255)
        ratios = (np.maximum(lum, own) + 0.05) / (np.minimum(lum, own) + 0.05)
        worst = float(np.percentile(ratios, 5))
        floor_ratio = rules.get("minContrast", 3.0)
        add("contrast (5th percentile)", worst >= floor_ratio, round(worst, 2), floor_ratio)
        if rules.get("colours"):
            allowed_lab = colour.srgb_to_lab(np.array([tokens.srgb(c) for c in rules["colours"]]))
            distance = float(colour.ciede2000(colour.rgb8_to_lab(median), allowed_lab).min())
            limit = tokens.rules.get("palette", {}).get("tolerance", 2.0)
            add("logo colour (dE00)", distance <= limit, round(distance, 2), limit, colour.to_hex(median / 255))
    else:
        add("contrast (5th percentile)", False, None, rules.get("minContrast", 3.0),
            "no pixels in the box differ from the background: the logo is invisible")
    return {"box": [x, y, w, h], "clear_zone": [x0, y0, x1 - x0, y1 - y0],
            "height_of_short_edge": round(h / short, 4), "position": position,
            "checks": checks, "pass": all(c["pass"] for c in checks)}


def run(frame_path, tokens, matte=None, box=None, template=None, others=None, other_boxes=(),
        viewport_width=None) -> dict:
    """Entry point used by the command line and the campaign report. The frame is a path or an array."""
    rgb = frame_path if isinstance(frame_path, np.ndarray) else frames.load_rgb(frame_path)
    coverage, score = None, None
    if matte:
        coverage = frames.load_matte(matte)
    elif template:
        if "logo" not in tokens.rules:
            raise brand_tokens.TokenError("the token file has no logo rules")
        floor = tokens.rules["logo"]["minHeight"]
        need = max(floor.get("pixels", 0), floor.get("ofShortEdge", 0) * min(rgb.shape[:2]))
        found = locate(rgb, frames.load_matte(template), max(int(need * 0.4), 12))
        score = found["score"]
        if score < MATCH_THRESHOLD:
            return {"box": None, "match_score": score, "pass": False,
                    "checks": [{"check": "logo found", "pass": False, "value": score, "limit": MATCH_THRESHOLD}]}
        coverage = found["coverage"]
    result = check(rgb, tokens, box=box, coverage=coverage,
                   others=frames.load_matte(others) if others else None,
                   other_boxes=other_boxes, viewport_width=viewport_width)
    if score is not None:
        result["match_score"] = score
    return result


def _box(text: str) -> list[float]:
    parts = [float(p) for p in text.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("expected x,y,width,height")
    return parts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Logo minimum size, clear space, proportion, colour and contrast.")
    parser.add_argument("frame")
    parser.add_argument("--tokens", required=True)
    how = parser.add_mutually_exclusive_group(required=True)
    how.add_argument("--matte", help="logo layer alone")
    how.add_argument("--box", type=_box, help="x,y,width,height")
    how.add_argument("--template", help="logo master with alpha, to search for")
    parser.add_argument("--others", help="matte of all non-logo layers")
    parser.add_argument("--other-box", action="append", default=[], type=_box, help="x,y,w,h of another element")
    parser.add_argument("--viewport-width", type=float, help="report height in points on a display this wide")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        boxes = [{"name": f"element {i + 1}", "box": b} for i, b in enumerate(args.other_box)]
        result = run(args.frame, brand_tokens.load_valid(args.tokens), args.matte, args.box, args.template,
                     args.others, boxes, args.viewport_width)
    except (OSError, ValueError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        extra = f"  match {result['match_score']}" if "match_score" in result else ""
        print(f"{'PASS' if result['pass'] else 'FAIL'}  logo box {result['box']}{extra}")
        for c in result["checks"]:
            note = f"  ({c['note']})" if c.get("note") else ""
            print(f"  {'ok  ' if c['pass'] else 'FAIL'}  {c['check']}: {c['value']}  limit {c['limit']}{note}")
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
