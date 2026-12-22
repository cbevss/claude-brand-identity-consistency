# Intermediate: a four-ratio campaign

End cards at 16:9, 1:1, 4:5 and 9:16 with mattes, supers and motion lists, containing three planted faults.

Run from the skill root:

```bash
python examples/intermediate/make_campaign.py --out out/campaign
python scripts/campaign_report.py out/campaign/campaign.manifest.json --out out/campaign/report
python examples/intermediate/make_campaign.py --out out/campaign-fixed --fixed
python scripts/campaign_report.py out/campaign-fixed/campaign.manifest.json --out out/campaign-fixed/report
```

Expected for the first report (exit 1):

| Fault | Where | Reported as |
|---|---|---|
| Logo sized from the width of the vertical frame | 9:16 | Across deliverables: end-card logo height spread 0.806, limit 0.25. The card passes on its own |
| Offer line under the logo | 1:1 | 3721 px of other layers in clear space |
| Hand-picked blue, wrong copy, linear headline move | 4:5 | Palette failures, 567 ms, `linear`, banned term, exclamation mark, brand name in capitals |

The second report passes (exit 0).

Status: Tested with Python 3.13.14, numpy 2.5.5, Pillow 13.0.0.
