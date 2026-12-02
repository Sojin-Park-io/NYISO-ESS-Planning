# slides: the presentation and its figures

**[`NYISO_ESS_Planning_Slides.pdf`](NYISO_ESS_Planning_Slides.pdf)**: the final deck (26 slides, December 2026): approach, the 2030 data set,
formulation, results and insights.

Code and images for the figures in the project slides
(*2026 Fall CE397 NYISO*, slides "Building the 2030 NYISO Zonal Dataset", steps 01–07).

## Folders

| Path | Content |
|---|---|
| `scripts/make_maps.py` | draws the seven zonal maps `figures/step1.png` … `step7.png` |
| `scripts/make_icons.js` | draws the step icons in `figures/icons/` (white, grey, orange, slate) |
| `figures/step1.png` … `step7.png` | the maps used on the slides (4.6 × 3.45 in, 300 dpi, transparent background) |
| `figures/icons/*.png` | step icons (512 × 512 px) |

## What each map shows

All maps use the same grey base map and the same zone markers (dark circle with the zone letter;
H, I and J are drawn just outside their zone with a short leader line).

| File | Slide step | Content | Data read |
|---|---|---|---|
| `step1.png` | 01 Zones | zone markers and zone names | — |
| `step2.png` | 02 Load | zones shaded by 2030 winter peak load, value per zone | `data_raw/data_v3/csv/DemData_v3__Targets2030.csv` (`winter_cp_mw_2030_31`) |
| `step3.png` | 03 Generators | capacity mix pie per zone, pie area ~ MW. Thermal: winter capability summed by **fuel class** (NUC, GAS, DUAL, OIL, OTHER), not by unit type. Renewables: installed capacity, scenario `firm_2030` (hydro, land + offshore wind, utility PV) | `data_v4/GenData_v4.xlsx` (`Generators`), `data_raw/data_v3/csv/REData_v3__Capacity.csv` |
| `step4.png` | 04 Transmission | 14 inter-zonal links (line width ~ winter forward limit): 12 existing (solid) and 2 new Propel NY lines N01 (I–K), N02 (J–K) (orange dashed, drawn beside the existing line of the same zone pair); four labelled interfaces | `data_v4/NetData_v4.xlsx` (`Lines`) |
| `step5.png` | 05 Policy goals | text boxes: 3,000 MW new bulk storage goal (constraint), CLCPA 70 % renewable (sensitivity case), DEC Peaker Rule in zone J (29 units, −652 MW) | values written in the script (from `data_v4/ESSData_v4.xlsx` `Goals` and `data_v3` GenData `Retiring`) |
| `step6.png` | 06 ESS | one large battery icon ("Candidate: Li-ion battery") | `figures/icons/ess_orange.png` |
| `step7.png` | 07 Winter storms | zones shaded by added demand in scenario S4 vs. S1 (GWh) | `data_raw/data_v3/csv/DemData_v3__Demand_2030.csv`, `DemData_v3__Demand_2030_S4.csv` |

Notes:
- Zone outlines are **approximate**: NYISO does not publish a zone boundary file, so
  `data_raw/gis/nyiso_zones_approx.geojson` merges county borders (see `scripts/build_zone_map.py`).
  They are for figures only and do not enter the model.
- The numbers in the step 05 boxes are typed in the script. If the goal or the retirements change, edit them there.
- In step 03, thermal values are winter capability and renewable values are nameplate capacity, so the pies show a
  capacity mix, not a like-for-like firm capacity.

## How to run

From the repository root:

```bash
pip install pandas numpy matplotlib openpyxl
node slides/scripts/make_icons.js     # once; needs react, react-dom, react-icons, sharp (npm)
python slides/scripts/make_maps.py    # writes slides/figures/step1.png ... step7.png
```

`make_maps.py` reads `figures/icons/ess_orange.png`, so run `make_icons.js` first on a fresh checkout
(the icons are also committed). Fonts: Liberation Sans (metric-compatible with Arial).

## Not here

The slides themselves live in the Claude Slides deck; the PowerPoint builder scripts used early on are not kept.
