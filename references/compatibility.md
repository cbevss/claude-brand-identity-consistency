# Compatibility

Statuses: `Tested` (run on the build machine), `Documented, not tested` (from documentation), `Conceptual` (reasoned, neither run nor documented).

| Item | Status | Notes |
|---|---|---|
| Python 3.13.14, numpy 2.5.5, Pillow 13.0.0 on Windows 11 | Tested | All scripts and tests; ICC conversion with a synthetic Display P3 profile |
| Python 3.10 to 3.12 | Conceptual | No newer syntax is used at run time |
| Linux, macOS | Conceptual | Paths use pathlib; not run |
| FFmpeg and ffprobe 9.1 (libx264) | Tested | Frame extraction, matrix fault test, advanced example |
| Older FFmpeg | Conceptual | The options used (`in_color_matrix`, `out_color_matrix`, `in_range`) are long standing; defaults can differ |
| Blender 5.3.1, Cycles CPU | Tested | `blender_brand.py`, Standard and AgX renders, and adding materials to an existing project |
| Blender 4.2 LTS to 4.5 | Documented, not tested | No working-space setting before 5.0 (assumed Linear Rec.709); the script enables nodes where needed |
| Blender 5.0 and later working spaces other than Linear Rec.709 | Documented, not tested | The script stops with a message |
| Remotion 4.0.551, React 19.3.1, TypeScript 7.1.2, Node 26.15.1 | Tested | Type check and twelve stills |
| Rendering with installed Chrome 159 (`CHROME_PATH`) | Tested | `chromeMode: chrome-for-testing` |
| Rendering with Remotion's downloaded headless shell | Documented, not tested | Used when `CHROME_PATH` is unset |
| `brand.css` in a browser | Documented, not tested | Output is checked as text only |
| Design Tokens 2025.10 files from other tools | Documented, not tested | Only files in this repository and the test cases were read |
| a98-rgb, prophoto-rgb, rec2020 tokens | Documented, not tested | Validated, not converted |
| HDR (PQ, HLG) video | Conceptual | Refused by transfer tag; no HDR file was run. HDR stills are not detected |

## Licences that affect users

Remotion is free for individuals, non-profits and for-profit organisations with up to 3 employees; larger for-profit organisations need a company licence (Remotion `LICENSE.md`, read on 2026-12-22). The Python scripts and the Blender script do not depend on Remotion.
