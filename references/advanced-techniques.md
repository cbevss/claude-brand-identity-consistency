# Advanced techniques

## Footage and lit products

- Palette compliance applies to graphics. For a product whose body is the brand colour, do not demand the token value in the render: lighting, exposure and the view transform legitimately change it. Match the material's base colour to the token, then compare the hue of a diffusely lit patch and record the result as an observation.
- In Blender, Khronos PBR Neutral is documented as matching sRGB base colours faithfully under grey-scale lighting, which suits product work where AgX would desaturate. Flat logos and supers are still safest composited in Standard after the product render.
- Grade first, then add brand graphics. A look LUT applied over supers moves every token.

## Gradients, fades and transparency

- A two-colour fade or tint is a `palette.mixes` entry. Mixes are sampled in encoded sRGB because browsers composite opacity that way; a compositor blending in linear light produces a different ramp and will be flagged, correctly, if the brand defined the encoded one.
- Grey is a mix of a dark and a light brand colour. A palette check therefore cannot tell a greyed logo from a legitimate tint; `logo_check.py` tests the logo's own colour against the approved versions.
- Do not sample frames in the middle of a transition. Put check frames on holds.

## Small elements

Flat scope with radius 2 needs a patch at least 5 px wide and tall, so hairlines and small type are never judged. Off patches under 0.1 % of judged pixels do not fail. For a small accent, run on a crop, or give a mask of that element alone (add `--scope mask` only for a solid shape in a lossless master).

## Template search

`logo_check.py --template` correlates the master's alpha with frame luminance, so it finds dark and light versions alike. It searches heights from about 40 % of the minimum and horizontal stretch from 0.94 to 1.06. A score under 0.6 means "not found". Expect misses on rotated, perspective-mapped or heavily textured placements; use a matte or a layout box there.

## Wide gamut and HDR

Tokens may be written in Display P3 or OKLCH, but the checkers compare 8-bit sRGB frames, and out-of-gamut tokens are clipped. For a P3 or HDR master, check the SDR BT.709 derivative here and verify the wide-gamut master in a colour-managed grading tool. PQ and HLG video is refused; BT.2020 and P3 primaries produce a warning because they are not converted. Still images with an embedded ICC profile, such as screenshots from a Display P3 screen, are converted to sRGB before judging.

## Co-branding

Keep one token file per brand and one mask per brand's area. Set the logos to equal optical weight rather than equal height, state the ratio agreed with the partner, and keep the larger of the two clear spaces between them.

## Continuous checks

The scripts are deterministic and exit non-zero on failure, so a render job can stop on them: validate tokens, export, fail the build if the committed theme differs from the export (`tests/test_export_and_tools.py` does this), render key frames, run the campaign report, keep `report.json` as the record.
