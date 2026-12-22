# Quality control

## Token file

- [ ] `tokens.py validate` reports 0 errors and 0 warnings
- [ ] Every colour confirmed against the guideline's screen value
- [ ] Contrast pairs cover every text and background combination actually used
- [ ] Proposed (unconfirmed) values are marked and listed for approval

## Each deliverable

| Check | Threshold | How |
|---|---|---|
| Per-colour drift | dE00 <= 2.0 | `palette_check.py` on the encoded file |
| Off-palette share of judged pixels | <= 1 % | same |
| Accent coverage | <= declared `maxShare` | same |
| Stream tags | matrix, primaries, transfer, range present | `ffprobe -show_streams` |
| Logo height | >= minimum | `logo_check.py` |
| Clear space | 0 px of other layers | `logo_check.py --others` |
| Safe margin | >= 5 % per side (or platform area, if larger) | `logo_check.py` |
| Logo proportion | within 2 % + 1 px | `logo_check.py` |
| Logo contrast | >= 3:1 at the 5th percentile of the background | `logo_check.py`, several frames over footage |
| Super contrast | >= 4.5:1 | `colour.py contrast`, sampled hex |
| Motion | brand durations within 34 ms, brand curves | `motion_tone_check.py` |
| Copy | spelling, banned terms, length, capitals | `motion_tone_check.py` |

## The set

- [ ] `campaign_report.py` exits 0
- [ ] End-card logo size spread within the declared limit (share of short edge)
- [ ] Each brand colour within dE00 2.0 between deliverables
- [ ] End-card hold within the declared range and consistent
- [ ] Contact sheet viewed at full size and at phone size
- [ ] Exceptions recorded: frame, rule, reason, approver

## What no check here covers

Typeface identity (that the right font actually rendered), font licences, sonic branding, imagery style, legal clearance of claims, and whether the work is any good. Check the first by comparing a rendered type specimen with the master; a missing font falls back silently.
