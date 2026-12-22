<p align="center">
  <img src="assets/banner.svg" alt="Brand Identity Consistency: Keep every frame of every video recognisably on brand" width="100%">
</p>

# Brand Identity Consistency

> Claude can turn brand rules into design tokens, export them to your renderers, and measure rendered frames and delivered video against them.

[![Validate](https://github.com/cbevss/claude-brand-identity-consistency/actions/workflows/validate.yml/badge.svg)](https://github.com/cbevss/claude-brand-identity-consistency/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/cbevss/claude-brand-identity-consistency?sort=semver)](https://github.com/cbevss/claude-brand-identity-consistency/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-informational)](https://agentskills.io)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-skill-8A63D2)](https://code.claude.com/docs/en/skills)

A brand guideline is only enforced if something checks the frames that ship. This skill keeps the rules in one Design Tokens file and checks output against it with CIEDE2000, logo geometry, motion and copy rules, and comparisons across aspect ratios.

It also separates design mistakes from pipeline faults. In the images below, the Blender view transform and the FFmpeg conversion changed brand colours although the source values were correct.

![Four renders of an end card: Blender Standard view and tagged H.264 pass, Blender AgX view and untagged H.264 fail](assets/previews/delivery_faults.png)

*Produced by `examples/make_previews.py delivery` from the advanced example: Remotion 4.0.551, Blender 5.3.1 Cycles CPU, FFmpeg 9.1. The brand is fictional.*

## What it does

- Validates brand token files (Design Tokens Format and Color modules, 2025.10) plus rules for palette, logo, motion, voice and campaign consistency.
- Exports tokens to CSS custom properties, a Remotion theme and Blender scene-linear colours.
- Judges frames or video per pixel with CIEDE2000, reports drift per brand colour and names likely pipeline faults.
- Checks logo minimum size, clear space, safe margin, proportion, position, colour and contrast, locating the logo from a matte, a layout box or a template search.
- Lints animation durations, easing curves and on-screen copy.
- Produces a campaign report with a contact sheet from stills or from timecodes in the delivered videos, comparing logo size and colour between deliverables.

## Use cases

- Checking a set of 16:9, 1:1, 4:5 and 9:16 cut-downs before delivery.
- Finding out why the brand blue looks different in the exported MP4 than in the design file.
- Setting up a Remotion or Blender project so colours and timings come from the brand file.
- Turning a PDF-style guideline into rules a render job can fail on.

## Install

Requires [Claude Code](https://code.claude.com/docs/en/setup). The commands use the [`skills` CLI](https://github.com/vercel-labs/skills), which needs Node.js 22.20 or newer.

Every project on this machine:

```bash
npx skills add cbevss/claude-brand-identity-consistency --agent claude-code --global --yes
```

One project (run in the project root):

```bash
npx skills add cbevss/claude-brand-identity-consistency --agent claude-code --yes
```

Without Node.js, clone the repository into your skills folder under the skill's name:

```bash
git clone https://github.com/cbevss/claude-brand-identity-consistency.git ~/.claude/skills/brand-identity-consistency
```

On Windows PowerShell use `git clone https://github.com/cbevss/claude-brand-identity-consistency.git "$HOME\.claude\skills\brand-identity-consistency"`. For a single project, clone into `.claude/skills/brand-identity-consistency` inside it.

Start a new Claude Code session, or run `/reload-skills`, then type `/brand-identity-consistency`.

To update: `npx skills update brand-identity-consistency --global`. To remove: `npx skills remove brand-identity-consistency --global --agent claude-code`.

To install the whole collection, see [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Use

Claude loads the skill when a request concerns brand compliance, or you can call it with `/brand-identity-consistency`.

```text
/brand-identity-consistency turn these guideline notes into a brand token file and validate it
Check renders/spot_v3.mp4, sampled twice a second, against our palette and tell me what is off and why.
The end card blue looks different after encoding. Find the cause.
Is the logo big enough and clear of the legal line in the 9:16 cut?
Export the brand tokens into our Remotion project and replace the hard-coded hex values.
Compare the four aspect ratios of this campaign and list every inconsistency.
Set up the Blender file so the brand colours render exactly.
```

## Example output

The intermediate example plants faults in a four-ratio campaign. `scripts/campaign_report.py` writes this contact sheet (logo box and clear zone drawn) and a report:

![Contact sheet of four end cards with pass and fail labels and a cross-deliverable logo size failure](assets/previews/campaign_sheet.png)

*Produced by `examples/make_previews.py campaign`, Python 3.13 and Pillow 13.0.0.*

```text
| Deliverable | Size | End logo (% short edge) | Position | End card (s) | Failures |
|---|---|---|---|---|---|
| 16x9 | 1280x720 | 9.0 | bottom-centre | 2.0 | 0 |
| 1x1 | 1080x1080 | 9.0 | bottom-centre | 2.0 | 1 |
| 4x5 | 1080x1350 | 9.0 | bottom-centre | 2.0 | 8 |
| 9x16 | 1080x1920 | 5.0 | bottom-centre | 2.0 | 0 |
```

A wrong blue that is easy to miss, and the overlay from `palette_check.py`:

![An end card beside the same card with the near-miss blue painted yellow](assets/previews/palette_overlay.png)

*Produced by `examples/make_previews.py campaign`. Grey areas in the overlay were not judged or are declared tints.*

## Compatibility

| Item | Status |
|---|---|
| Python 3.13, numpy 2.5.5, Pillow 13.0.0, Windows 11 | Tested |
| FFmpeg 9.1 | Tested |
| Blender 5.3.1 | Tested |
| Remotion 4.0.551 | Tested |
| Blender 4.2 to 4.5 | Documented, not tested |
| Linux, macOS | Conceptual |

Details are in `references/compatibility.md`.

## Requirements

To use the guidance: Claude Code.

To run the scripts: Python 3.10 or newer (tested on 3.13) with `numpy` and `Pillow`. Video input needs `ffmpeg` and `ffprobe` on PATH. The Blender script needs Blender. The advanced example needs Node.js and Remotion, which requires a paid company licence for for-profit organisations with more than 3 employees ([terms](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md)).

## Repository structure

```text
SKILL.md                  instructions Claude follows
references/               fundamentals, workflows, advanced, QC, compatibility, troubleshooting, sources
scripts/
  tokens.py               load, resolve and validate tokens
  export_tokens.py        CSS, Remotion and Blender exporters
  colour.py               Lab, CIEDE2000, contrast, fault diagnosis
  frames.py               image loading and video frame extraction
  palette_check.py        palette compliance
  logo_check.py           logo rules
  motion_tone_check.py    motion and copy lint
  campaign_report.py      set-wide report and contact sheet
  blender_brand.py        brand materials and card render
  validate.py             repository structure check
templates/                token file, rules schema, manifest, motion list, intake brief
examples/                 basic, intermediate, advanced, shared artwork, preview builder
tests/                    pytest suite and CIEDE2000 test pairs
assets/                   banner and previews
```

## Testing and validation

```bash
python -m pip install -r tests/requirements.txt
python scripts/validate.py
python -m pytest tests -q
```

The tests cover the 34 published CIEDE2000 pairs, token validation and resolution, palette shares on synthetic frames with known answers, logo faults, the planted campaign faults, the exporters, an FFmpeg matrix fault (skipped without FFmpeg) and inputs that could cause a false pass (misspelt rules, opaque mattes, wide-gamut screenshots, HDR), and a Blender render (skipped unless `blender` is on PATH or `BLENDER` is set). CI runs the validator and tests on Ubuntu without FFmpeg or Blender.

Local result: 84 passed, 1 skipped (Python 3.13.14, FFmpeg 9.1 on PATH); 80 passed, 5 skipped with neither FFmpeg nor Blender. The test skipped locally is the Blender one; `blender_brand.py` was run separately in Blender 5.3.1 for the advanced example and on an existing project file.

Not tested: Linux and macOS, Blender 4.x, real photographic footage, and token files written by other tools.

## Troubleshooting

| Problem | Fix |
|---|---|
| The MP4 fails but the PNG passes | Convert and tag BT.709 when encoding; see `references/workflows.md` |
| A shot with footage fails badly | Pass a graphics matte with `--mask` and keep the default flat scope |
| The logo is not found by template | Give `--matte` or `--box` |
| Blender colours look flat or dark | Use the Standard view transform for brand graphics |

More in `references/troubleshooting.md`.

## FAQ

**Why CIEDE2000 and not hex comparison?** Codecs and antialiasing change values by a few levels; a perceptual difference separates that noise from a wrong colour.

**Can it check footage?** Only the graphic layers on it, through a matte. It does not judge whether photography fits the brand.

**Does it read PDF guidelines?** The scripts do not. Claude can read them and fill the token file, which you should then confirm.

**Can it identify fonts?** No. Compare a rendered specimen with the master.

**Is the token file usable elsewhere?** It follows the Design Tokens format; the brand rules sit in `$extensions`, which other tools should preserve and ignore.

## Known limitations

- Comparison is on 8-bit sRGB frames. PQ and HLG video is refused, wide-gamut primaries are only reported, and out-of-gamut token colours are clipped.
- Antialiased edges, hairlines and small type are not judged in the default scope.
- Off patches below 0.1 % of judged pixels do not fail.
- Accent coverage limits are a share of judged pixels, not of the whole frame.
- Greys that lie on a declared mix ramp pass the palette check; the logo colour check covers the logo only.
- Matrix faults cannot be detected on neutral colours.
- The frame-only clear-space estimate is advisory on textured backgrounds.
- Template search does not handle rotation or perspective.
- The thresholds are working defaults measured on synthetic graphics, not an industry standard.

## Related skills

- [cinematic-art-direction](https://github.com/cbevss/claude-cinematic-art-direction) defines a visual language before production.
- [premium-design-critique](https://github.com/cbevss/claude-premium-design-critique) judges design quality.
- [cinematic-logo-reveals](https://github.com/cbevss/claude-cinematic-logo-reveals) animates the logo.
- [multi-aspect-ratio-production](https://github.com/cbevss/claude-multi-aspect-ratio-production) reframes and lays out each ratio.
- [commercial-copywriting](https://github.com/cbevss/claude-commercial-copywriting) writes and times the words.

The collection hub is [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Contributing

Corrections with a primary source and reproducible bug reports are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).

If this skill saves you time, a star helps other people find it.

## License

[MIT](LICENSE). The CIEDE2000 test values in `tests/data/sharma2005.tsv` are reproduced from the data published by Sharma, Wu and Dalal, cited in `references/sources.md`.
