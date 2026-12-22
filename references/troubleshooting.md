# Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `no $type on the token, its reference or a parent group` | DTCG forbids guessing types | Add `$type` to the token or a group |
| `a colour is an object with colorSpace and components` | Hex strings are the pre-2025 style | Use the object form; `hex` is the fallback field |
| Video fails, the same frame as PNG passes | Conversion matrix or range in the encode | Re-encode as in `references/workflows.md`; confirm with `colour.py diagnose` |
| "colour matrix is not tagged" | File carries no `color_space` | Tag it, and convert with the same matrix; `--matrix` overrides for the check only |
| `ffprobe` shows `color_primaries=unknown` although you passed `-color_primaries` | Frame properties from the filter chain take precedence (seen with FFmpeg 9.1) | Tag inside the chain with `setparams` |
| Footage frame fails with huge off share | Palette rules applied to photography | `--mask graphics.png` with the default flat scope |
| Supers fail with many small off clusters close to brand colours | `--scope mask` judges antialiased edges and chroma bleed | Use the default flat scope with the same mask |
| `unknown rule` from `tokens.py` | Misspelt or unsupported key in the rules block | Use the names in `templates/brand-rules.schema.json`; put notes in `$description` on tokens |
| `the video is HDR` | PQ or HLG transfer | Check the SDR BT.709 version |
| `no pixels to evaluate` | No flat areas, or empty mask | `--scope all`, or check the mask |
| Off share passes but overlay shows nothing judged on text | Flat scope skips thin strokes | Mask the element, or lower `--radius` to 1 |
| Logo "not found" with `--template` | Rotated, distorted beyond 6 %, or busy background | Use `--matte` or `--box` |
| Proportion error on a correct logo | `aspectRatio` taken from a padded canvas | Use the alpha bounding box |
| "clear zone disturbed (estimated)" on a textured plate | The estimate treats texture as intrusion | Supply `--others` |
| Blender script exits 0 despite an error | Missing flag | Add `--python-exit-code 1` |
| `working space is ...; these values are Linear Rec.709` | Blend file uses another working space | Set Color Management, Working Space back to Linear Rec.709, or convert the values |
| Remotion still hangs or cannot find a browser | No headless shell | Set `CHROME_PATH` to an installed Chrome, or let Remotion download its shell |
| Fonts differ between machines | Token fonts resolved from the system | Ship licensed font files and load them in the composition |
