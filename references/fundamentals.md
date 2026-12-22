# Fundamentals

## The token file

The format is the Design Tokens Community Group's Format Module and Color Module, version 2025.10 (a Final Community Group Report, not a W3C Standard).

| Point | Rule |
|---|---|
| Token | An object with `$value` (or a `$ref` to a value); anything else is a group |
| Type | Own `$type`, else the referenced token's, else the nearest group's; never guessed |
| Colour | `{"colorSpace": "srgb", "components": [0..1 x3], "alpha": 0..1, "hex": "#rrggbb"}`; `hex` is only a fallback |
| Dimension | `{"value": n, "unit": "px" or "rem"}` |
| Duration | `{"value": n, "unit": "ms" or "s"}` |
| Easing | `cubicBezier`: `[x1, y1, x2, y2]`, x in 0..1, y unbounded |
| Alias | `"{group.token}"` targets a whole token; `$ref` with a JSON Pointer can reach inside a value |
| Group reuse | `$extends` deep-merges another group |
| Names | No leading `$`, no `{`, `}` or `.`; case sensitive |

The standard has no types for clear space, minimum size or voice. They go under `$extensions` with a reverse-domain key, which other tools must preserve. Alias strings inside that block are resolved by these scripts only. The block is validated against `templates/brand-rules.schema.json`; unknown keys are errors.

`tokens.py` checks every type above. It converts sRGB, linear sRGB, Display P3, HSL, HWB, Lab, LCH, OKLab, OKLCH and XYZ to sRGB (clipping out-of-gamut values). Out-of-gamut tokens produce a warning, since exports use the clipped value. `a98-rgb`, `prophoto-rgb` and `rec2020` are validated but not converted: add an sRGB token for checking.

## Colour difference

Frames and tokens are compared in CIELAB referred to D65 (the sRGB white, no adaptation), using CIEDE2000 with kL = kC = kH = 1. CSS `lab()` is D50-referred. The DTCG Color Module names no white point for `lab` and `lch`; these scripts follow CSS and adapt from D50 with a Bradford matrix first.

sRGB decoding: `c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ^ 2.4`.

CIEDE2000 corrects CIELAB's unevenness with weights for lightness, chroma and hue and a rotation term near 275 degrees (blue). Implementations commonly get the mean hue wrong; `tests/data/sharma2005.tsv` holds the 34 published pairs that catch it, and this implementation matches all of them to within 0.0001.

Reading the number for flat graphics (working thresholds, not a standard):

| dE00 | Meaning here |
|---|---|
| 0 to 1 | Quantisation and codec noise; a correct 8-bit H.264 round trip measured 0.36 to 0.96 |
| 2 | Default tolerance |
| 2 to 5 | The wrong version of the right colour: look for a pipeline fault |
| over 5 | A different colour |

## How pipeline faults move brand colours

Computed by `colour.py` for the example palette (dE00 from the token):

| Fault | ink `#14222b` | paper `#f4efe6` | tide `#1f6f8b` | ember `#e2574c` | sand `#d9c7a3` |
|---|---|---|---|---|---|
| 709 decoded as 601 | 0.92 | 0.28 | 4.18 | 5.60 | 0.92 |
| 601 decoded as 709 | 0.91 | 0.29 | 3.85 | 5.27 | 0.91 |
| Limited shown as full | 3.68 | 3.90 | 1.32 | 3.09 | 3.47 |
| Full expanded again | 4.19 | 3.98 | 1.43 | 3.41 | 3.78 |
| Linear written unencoded | 9.46 | 5.65 | 23.79 | 14.86 | 15.49 |
| sRGB curve applied twice | 22.25 | 2.91 | 23.24 | 17.11 | 8.85 |
| P3 values read as sRGB | 1.31 | 0.52 | 2.94 | 3.18 | 1.54 |
| sRGB values read as P3 | 1.62 | 0.63 | 1.48 | 3.28 | 1.75 |

Consequences: a matrix fault is invisible on neutrals; a range fault is weakest on mid-tones. Check frames that contain a saturated colour and a near-black.

## Contrast

WCAG 2.2 ratio `(L1 + 0.05) / (L2 + 0.05)` with `L = 0.2126 R + 0.7152 G + 0.0722 B` in linear light. SC 1.4.3 asks 4.5:1 for text and 3:1 for large text; text that is part of a logo or brand name is exempt. WCAG is written for web content, so its use on video is a house rule: 4.5:1 for supers, 3:1 for the logo. The example pairs measure 14.18 (paper on ink), 9.78 (ink on sand), 4.95 (paper on tide), 4.41 (ink on ember) and 3.22 (paper on ember: large type only).

## Logo geometry

- **Clear space**: an empty margin of `k x logo height` on all sides, measured from the logo's bounding box. Brands often define k from a part of the mark; convert it. One public example (Boise State University) uses half the logo height on all sides and applies it to the document edge too, which this skill also does.
- **Minimum size**: `max(pixels, ofShortEdge x short edge)` in the delivered frame. Pixels in the file are not size on a screen: a 1080 px wide vertical video on a 390 pt wide phone is scaled by 0.361, so 48 px is about 17 pt. `logo_check.py --viewport-width 390` prints this.
- **Safe margin**: EBU R 95 sets 16:9 television safe areas at 3.5 % (action) and 5 % (graphics) per side. The default `safeMargin` is 0.05. Social platforms overlay far larger areas; take those from the platform.
- **Proportion**: width / height of the box against the master, allowing 2 % plus one pixel of rounding.
