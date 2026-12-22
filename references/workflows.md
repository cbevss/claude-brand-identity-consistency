# Workflows

Commands assume `$SKILL` is the skill folder.

## 1. Onboard a brand

1. Collect guidelines, master logo files and any existing theme code. Fill `templates/brand-brief.md`.
2. Sample real values only from vector or PNG masters. A colour picked from a JPEG, a screenshot or a video already carries the faults you are trying to catch.
3. Copy `templates/brand.tokens.json`, replace values, delete rules the brand does not have.
4. `python "$SKILL/scripts/tokens.py" validate brand.tokens.json`.
   - Contrast pair fails: the guideline allows an unreadable combination. Report it; do not lower `min` on your own.
   - Hex warning: the file has two different values for one colour. Ask which is right.
5. Set `logo.aspectRatio` from the alpha bounding box of the master, not from its canvas (padding in the file is not part of the logo).

## 2. Produce with the brand

1. `python "$SKILL/scripts/export_tokens.py" brand.tokens.json --out out/brand`.
2. Remotion: import `theme.ts`; size with `scale(width, height)`; time with `frames(name, fps)` and `easing(name)`.
3. CSS or HTML renders: include `brand.css` and use `var(--color-accent)`.
4. Blender: run `blender_brand.py` to create `brand/...` materials. To add them to an existing project: `blender -b project.blend --python-exit-code 1 --python "$SKILL/scripts/blender_brand.py" -- --colours out/brand/brand_colours.json --save project_brand.blend`. This sets the view to Standard, resets exposure and gamma, and changes no other render setting; with `--view keep` it leaves the view of a lit scene alone. Running it again updates the same materials.
5. Give each composition a `layer` switch (all, logo, others) and render the mattes from the same code, so they cannot disagree with the frame. `examples/advanced/remotion/render.mjs` does this.

## 3. Audit delivered files

1. Extract and check: `python "$SKILL/scripts/palette_check.py" --tokens brand.tokens.json spot.mp4 --every 0.5 --overlay-dir out/overlay`.
2. Read the report in this order:
   - "colour matrix is not tagged": a delivery defect by itself.
   - Per-colour failures with a likely cause: fix the encode (below), do not edit artwork.
   - Off clusters: open the overlay; magenta is off, yellow is near.
3. Footage frames will fail an unmasked check. Provide `--mask graphics.png` and keep the default flat scope, or check only graphic frames. Do not switch to `--scope mask` here: in a correct BT.709 H.264 file, antialiased type and 4:2:0 chroma bleed put 4.9 % of a white-on-green super off palette, while the flat scope passes it.
4. Re-encode and check again. A tagged, converted H.264 encode:

```bash
ffmpeg -i master.png -vf "scale=out_color_matrix=bt709:out_range=limited:flags=accurate_rnd+full_chroma_int,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709" \
  -c:v libx264 -crf 16 out.mp4
ffprobe -v error -show_entries stream=color_range,color_space,color_transfer,color_primaries -of default=nw=1 out.mp4
```

Tag with the `setparams` filter and confirm with `ffprobe`. With FFmpeg 9.1, the output options `-color_primaries bt709 -color_trc bt709` after this filter chain left primaries and transfer `unknown`; `setparams` set all four.

`-color_trc bt709` is the conventional tag for SDR delivery. These scripts decode with the matrix and range only and do not apply a transfer conversion.

## 4. Campaign sign-off

1. Write a manifest (`templates/campaign.manifest.json`): one entry per deliverable, at least the end card and one super frame each. Use stills while working; for sign-off use the delivered file with a time: `{"file": "spot_9x16.mp4", "time": 8.5, "role": "endcard", ...}`. Mattes and boxes stay valid as long as the video has the same size as the master.
2. Run `campaign_report.py`. Fix in this order: token or export faults (they affect everything), then per-ratio layout, then copy and motion.
3. Open `sheet.png`. The numbers cannot see hierarchy, crowding outside the clear zone, or a logo that is legal and still looks lost.
4. File `report.md` with the exceptions list.

## Decision points

| Question | If yes | If no |
|---|---|---|
| Is the element a flat brand graphic? | Exact colour, Standard view, palette check | It is a lit surface: judge the material, not the pixel |
| Is the logo over footage? | Check contrast on several frames across the shot | One frame is enough |
| Does the guideline give a clear-space part (for example the symbol width)? | Convert to logo heights and record the conversion | Propose 0.5 and get it approved |
| Is a partner brand on screen? | Give its area a mask and its own token file; run both | Single palette |
| Is delivery HDR or wide gamut? | See `references/advanced-techniques.md` | sRGB tokens, BT.709 delivery |
