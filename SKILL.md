---
name: brand-identity-consistency
description: "Enforces a brand across video: design tokens for colour, type, logo and motion; CIEDE2000 palette checks on frames; logo clear space and minimum size; CSS, Remotion and Blender export; campaign reports. Use for off-brand or shifted colours, wrong logo size or placement, inconsistent cuts and aspect ratios. Not for inventing a look (cinematic-art-direction), critique (premium-design-critique) or logo animation (cinematic-logo-reveals)."
license: MIT
compatibility: "Scripts need Python 3.10 or newer with numpy and Pillow. Video input needs FFmpeg and ffprobe. Blender 4.2 or newer and Node with Remotion 4 are needed only for those exports."
metadata:
  author: cbevss
  version: "1.0.0"
  collection: cinematic-production-skills
  category: brand-and-campaign
---

# Brand identity consistency

Turn a brand's rules into one token file, drive every renderer from it, and measure the frames that come out. The core principle: **a brand rule that is not a number cannot be enforced, and a rule checked on the design file but not on the delivered video has not been checked.** Most "wrong brand colour" reports are pipeline faults (matrix, range, view transform), not design mistakes.

## Settle first

Inspect before asking: existing brand guidelines, token or theme files, hex values in code (search for `#[0-9a-fA-F]{6}`), logo artwork, render settings (Blender view transform, FFmpeg colour flags), deliverable list.

Ask only what the files cannot answer:

1. Which values are authoritative, and in which colour space? A print or Pantone value is not a screen value.
2. Where does photography appear? Palette rules apply to graphic layers, not to footage.
3. What are the deliverables (ratios, sizes, frame rate) and who approves exceptions?

If there are no guidelines, fill `templates/brand-brief.md`, mark guessed values "proposed", and do not present them as the brand's rules.

## Choose the approach

| Need | Use | Avoid |
|---|---|---|
| One source of truth | Design Tokens file with a brand rules block (`templates/brand.tokens.json`) | Hex values typed into each composition |
| Judge colour difference | CIEDE2000 on CIELAB | RGB distance, hex equality |
| Flat graphics and end cards | `palette_check.py --scope flat` | Judging antialiased edges |
| Graphics over footage | `--mask graphics.png` with the default flat scope; render the matte from the same code | Expecting footage to be on palette; `--scope mask` on type or encoded video (edges and chroma bleed fail) |
| Locate the logo | Layer matte, then layout box, then template search | Eyeballing a screenshot |
| Test clear space | Matte of all other layers | The frame-only estimate as final sign-off |
| Blender brand colours | Linear values, emission, Standard view | Hex typed into a colour socket as if it were linear; AgX |
| Fade or tint in a brand | Declare it in `palette.mixes` | Raising the tolerance until it passes |

## Workflow

1. **Write the tokens.** Colours as `{colorSpace, components, hex}`, motion as `duration` and `cubicBezier`, rules under `$extensions["io.github.cbevss.brand"]`. Exit check: `tokens.py validate` reports 0 errors (misspelt or unknown rules are errors, because an ignored rule is a false pass) and every warning is explained.
2. **Export, never retype.** `export_tokens.py` to CSS, Remotion and Blender. Exit check: no literal brand hex remains in composition code.
3. **Render with mattes.** For each key frame also render the logo alone and everything but the logo. Exit check: mattes match the frame size.
4. **Check the masters** with `palette_check.py` and `logo_check.py`. Exit check: every frame passes or has a written exception.
5. **Check the delivered files**, not the masters: run `palette_check.py` on the encoded video. Include a saturated brand colour in at least one checked frame, because neutrals do not reveal matrix faults. Exit check: per-colour drift at or below tolerance.
6. **Check the set.** `campaign_report.py` over all ratios and cuts. For sign-off point each frame at the delivered video (`"file": "cut.mp4", "time": 8.5`), not at the master still. Choose times on holds, never inside a transition. Exit check: exit code 0, and the contact sheet reviewed by eye.

## Rules and reasons

- **Measure drift per colour, not only off-palette area.** A shifted export leaves almost every pixel "nearly right"; the median colour per token exposes it.
- **Tolerance dE00 2.0, warn 5.0 for flat graphics.** Measured here: a correct 8-bit H.264 round trip cost up to 0.96, a matrix fault on the blue and red cost 3.9 to 5.6.
- **Diagnose before correcting.** `colour.py diagnose` names the fault; repainting a source colour to compensate breaks every other output.
- **Tag and convert together.** FFmpeg filter chain: `scale=out_color_matrix=bt709:out_range=limited,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709`, then confirm with `ffprobe`. Tags alone change the label, not the pixels.
- **Blender flat brand elements need Standard view.** AgX turned the paper `#f4efe6` into `#c1bfbc` here. For a lit 3D product under a tone-mapped view, composite logo and supers after the view transform.
- **Size the logo from the short edge**, so 16:9 and 9:16 carry the same weight. Scaling by width shrinks it on vertical.
- **Clear space scales with the logo** (a multiple of its height), and also applies to the frame edge.
- **Never stretch, recolour or restyle the master** to make a layout fit; change the layout.
- **`maxShare` counts judged pixels, not the whole frame.** With a mask or a textured background the denominator shrinks; judge accent coverage on flat frames without a mask.
- **Every exception is recorded** (frame, rule, who approved). Loosening a threshold silently removes the rule for all later work.

## Failure, cause, fix

| Failure | Cause | Fix |
|---|---|---|
| Blues and reds shift, greys fine | BT.601/709 matrix mismatch | Convert and tag bt709 |
| Blacks lifted or crushed | Full and limited range confused | Set ranges explicitly |
| Everything flatter and darker from Blender | AgX or Filmic view on brand elements | Standard view, or composite after |
| Colours far too dark in Blender | sRGB hex read as linear, or the reverse | Use `brand_colours.json` |
| Palette check passes but logo looks grey | Grey lies on a declared mix ramp | Run `logo_check.py`, which tests logo colour |
| Small accent wrong, check passes | Below 0.1 % of the judged pixels | Check a crop, or `--mask` that element alone |
| Logo unreadable on a shot | Contrast measured on average, not worst case | Use the approved reverse version or a plate |
| Vertical cut feels like another brand | Sizes scaled by width | Scale by short edge, run the campaign report |

## Acceptance criteria

- Token file validates; contrast pairs meet their declared minima.
- Each brand colour on delivered files: drift dE00 at or below 2.0; off-palette share at or below 1 % of judged pixels.
- Logo: at least the minimum height; clear space free of other layers; inside the 5 % safe margin; proportion within 2 % plus one pixel; worst-case contrast at least 3:1; colour within tolerance of an approved version.
- Motion uses brand durations (within one 30 fps frame) and curves; supers pass the voice rules.
- Across the set: end-card logo size spread within the declared limit, colour drift between deliverables at or below 2.0.

## Scripts

All take `--help`. Exit codes: 0 pass, 1 rule failed, 2 bad input.

| Script | Command |
|---|---|
| Validate or resolve tokens | `python "${CLAUDE_SKILL_DIR}/scripts/tokens.py" validate brand.tokens.json` |
| Export | `python "${CLAUDE_SKILL_DIR}/scripts/export_tokens.py" brand.tokens.json --out out/brand` |
| Palette compliance | `python "${CLAUDE_SKILL_DIR}/scripts/palette_check.py" --tokens brand.tokens.json spot.mp4 --overlay-dir out/overlay` |
| Logo rules | `python "${CLAUDE_SKILL_DIR}/scripts/logo_check.py" frame.png --tokens brand.tokens.json --matte logo.png --others others.png` |
| Motion and copy | `python "${CLAUDE_SKILL_DIR}/scripts/motion_tone_check.py" cut.json --tokens brand.tokens.json` |
| Campaign report | `python "${CLAUDE_SKILL_DIR}/scripts/campaign_report.py" campaign.manifest.json --out out/report` |
| Colour maths and diagnosis | `python "${CLAUDE_SKILL_DIR}/scripts/colour.py" diagnose --expected "#1f6f8b" --observed "#18698e"` |
| Frames from video | `python "${CLAUDE_SKILL_DIR}/scripts/frames.py" extract spot.mp4 --out out/frames --every 0.5` |
| Blender materials | `blender -b -t 4 --python-exit-code 1 --python "${CLAUDE_SKILL_DIR}/scripts/blender_brand.py" -- --colours out/brand/brand_colours.json --save brand.blend` (put an existing `project.blend` before `--python` to add them to it; `--view keep` leaves its view transform) |

## Read when

| File | Open it when |
|---|---|
| `references/fundamentals.md` | Choosing tolerances, or explaining dE00, linear light, clear space or the token format |
| `references/workflows.md` | Onboarding a brand, running a campaign, or auditing delivered files |
| `references/advanced-techniques.md` | Footage, gradients, HDR or wide gamut, co-branding, exceptions, CI |
| `references/quality-control.md` | Signing off a deliverable or a set |
| `references/troubleshooting.md` | A check fails unexpectedly or a colour is wrong |
| `references/compatibility.md` | Before relying on a tool version or platform |
| `references/sources.md` | A claim needs its source |
| `templates/brand.tokens.json` | Starting a token file |
| `templates/brand-rules.schema.json` | Editing the rules block |
| `templates/campaign.manifest.json` | Describing deliverables for the report |
| `templates/motion-and-copy.json` | Listing animations and supers |
| `templates/brand-brief.md` | Guidelines are missing or vague |
| `examples/basic/README.md` | A first palette check |
| `examples/intermediate/README.md` | A multi-ratio campaign with faults to find |
| `examples/advanced/README.md` | One token file driving Remotion, Blender and FFmpeg |

## Related skills

If a neighbour is not installed, state the boundary and continue with the basics.

- `cinematic-art-direction`: invents the look; this skill enforces it once chosen.
- `premium-design-critique`: aesthetic judgement; this skill only reports rule compliance.
- `cinematic-logo-reveals`: animates the logo; check its end frame here.
- `multi-aspect-ratio-production`: reframes for each ratio; check the results here.
- `commercial-copywriting`: writes and times copy; this skill only lints brand voice.
