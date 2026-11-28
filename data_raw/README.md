# data_raw: everything behind the model inputs

The model reads only `data_v4/`. This folder holds what `data_v4/` was made from: the original sources and the
intermediate data sets. `SOURCES.md` lists every source (file here or link, version, licence, which sheets use it).

```
data_raw/
├── SOURCES.md            source register (start here)
├── nyiso/                NYISO documents: 2026 Gold Book, reserves/ (requirements, demand curves), largeload/ (Power Trends),
│                         load/ (actual hourly load of the cold events), outlook_2023_2042/ (fuel prices)
├── nrel/                 NREL 2025 ATB workbook and battery cost report
├── nysrc/                NYSRC winter fuel constraint recommendations
├── eia/                  EIA-930 solar output (shape of utility PV)
├── weather/              ERA5 temperatures of the cold events (cold-weather outages)
├── gis/                  county outlines and the approximate NYISO zone map (used by the figures)
├── ext/                  files copied from public GitHub repos, upstream folder layout kept (NYgrid-python, MIT licence)
├── derived/              small summaries of sources that are too large to store
├── data_gb26_parsed/     INTERMEDIATE: tables parsed from the Gold Book PDF (scripts/parse_gb26*.py)
├── data_v3/              INTERMEDIATE: the working data set with all source tables and steps (scripts/build_data_v3.py);
│                         csv/ has every sheet as csv. data_v4 is cut from it by scripts/build_data_v4.py
└── local/                your own scratch files (git-ignored)
```

Chain: sources -> `data_gb26_parsed/` -> `data_v3/` -> `data_v4/` (model inputs). The commands are in the top-level README.

Two files of this folder are read when the model runs, for output only (not model inputs):
`gis/nyiso_zones_approx.geojson` (zone map of the figures) and `data_v3/csv/ESSData_v3__ESS_planned.csv`
(interconnection queue shown next to the result in case comparisons).

Adding a source
1. Save the file under the matching folder with a descriptive name (`<org>/<title>-<date>.pdf`).
2. In `SOURCES.md`, add or update its row (path, version, where it is used).
3. Commit it on a branch with the script change that uses it.

Files over ~50 MB do not go here. Store totals or an extract in `derived/` and link the original.
