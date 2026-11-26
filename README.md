# NYISO zonal ESS planning (Energy System Operation, group project)

Two-stage stochastic sizing and siting of energy storage for the NYISO 11-zone system (A-K) in 2030,
with winter-storm scenarios. No imports.

## Layout

| path | what |
|---|---|
| `data_v3/` | input workbooks `GenData_v3.xlsx`, `NetData_v3.xlsx`, `DemData_v3.xlsx`, `REData_v3.xlsx`, `GoalData_v3.xlsx`, `ESSData_v3.xlsx`, `DataSources_v3.xlsx` |
| `data_v4/` | **model inputs only** (what the planning model reads): `DemData_v4`, `REData_v4`, `GenData_v4`, `NetData_v4`, `ESSData_v4`, and `DataSources_v4.xlsx` (source of every column). Cut from `data_v3` by `scripts/build_data_v4.py` |
| `data_v3/csv/` | the same sheets as csv, `<Book>_v3__<Sheet>.csv` (diff-friendly) |
| `data_gb26_parsed/` | tables parsed from the 2026 Gold Book (units, Table IV-1a, IV-7, III-3a/b) |
| `load_data.py` | `load_all("data_v3")`, `fleet_2030`, `network_2030`, `winter_scenario`, `scenario_set` |
| `scripts/` | `build_data_v3.py` (rebuilds `data_v3/` from `data_raw/`), `parse_gb26*.py` (Gold Book PDF -> csv), `aggregate_generators.py` (representative generators -> `data_v3/GenAgg_v3.xlsx`) |
| `docs/` | model formulation (`nyiso_storage_planning.tex` / `.pdf`) |
| `model/` | optimisation code: `deterministic.py` (one scenario) and `stochastic.py` (two-stage, four winter scenarios). See `model/README.md` |
| `data_raw/` | original sources (Gold Book PDF, NYgrid files) and `SOURCES.md`, the register of every source and link |

`DataSources_v3.xlsx` lists the source of every sheet and column; sheet `ModelDataCheck` lists which
model parameters are verified, proxies, or assumptions.

## Quick start

```python
from load_data import load_all, fleet_2030, scenario_set, ZONES
D = load_all("data_v3")
fleet = fleet_2030(D)                 # existing units - retirements + new units
for sid, prob, dem in scenario_set(D):  # 4 winter scenarios with probabilities
    print(sid, prob, dem["NYCA"].max())
```

## Rebuilding the data

Everything needed is in `data_raw/`:

```bash
pdftotext -layout data_raw/nyiso/2026-Gold-Book-Public.pdf data_raw/local/gb26.txt
python scripts/parse_gb26.py      data_raw/local/gb26.txt data_gb26_parsed/gb26_units.csv
python scripts/parse_gb26_iv1a.py data_raw/local/gb26.txt data_gb26_parsed/gb26_iv1a.csv
python scripts/parse_gb26_iv7.py  data_raw/local/gb26.txt data_gb26_parsed/gb26_iv7.csv
python scripts/parse_gb26_iii3.py data_raw/local/gb26.txt data_gb26_parsed
python scripts/build_data_v3.py   # reads data_raw/ext and data_gb26_parsed, writes data_v3/
python scripts/aggregate_generators.py   # data_v3 -> data_v3/GenAgg_v3.xlsx
python scripts/build_data_v4.py   # data_v3 -> data_v4 (model inputs only)
```

## Working together

- `main` always holds data and code that run. Work on a branch (`data/<topic>`, `model/<topic>`) and open a pull request.
- Change data by editing `scripts/build_data_v3.py` (or adding a script) and rebuilding, not by hand-editing the xlsx;
  the csv copies then show the change in the PR diff.
- A new data version (`v4`) goes in a new folder `data_v4/`; record what changed in that README sheet and in `DataSources`.
- Files over ~50 MB (e.g. multi-year hourly data) go in `data_raw/` or Git LFS, not plain git.

Requirements: Python 3.10+, `pandas`, `numpy`, `openpyxl`; the models also need `scipy`, `gurobipy` and `matplotlib` (`pip install -r requirements.txt`).
