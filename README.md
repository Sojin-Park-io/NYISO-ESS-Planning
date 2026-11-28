# NYISO zonal ESS planning (Energy System Operation, group project)

Two-stage stochastic sizing and siting of energy storage for the NYISO 11-zone system (A-K) in 2030,
with winter-storm scenarios. No imports.

## Layout

| path | what |
|---|---|
| `model/final.py` | **the final code**: every modeling option as a switch, case sets, results, decision variables and figures. `python -m model.final` |
| `model/OPTIONS.md` | how to set options and write your own cases |
| `model/basic/` | base model: deterministic and two-stage stochastic |
| `model/modelingoption/` | one option per file: operating reserves, large loads, cold-weather outages, limit on unserved energy, storage cost |
| `model/plot_results.py` | figures of a run or a case set |
| `data_v4/` | **the model inputs** (the only data the optimisation reads); `DataSources_v4.xlsx` gives the source of every column |
| `data_raw/` | everything behind the inputs: original sources (`SOURCES.md`), and the intermediate data sets `data_gb26_parsed/` and `data_v3/` |
| `scripts/` | builds the data: `parse_gb26*.py`, `build_data_v3.py`, `aggregate_generators.py`, `build_data_v4.py`, `build_reserve_v4.py`, `build_largeload_v4.py`, `fetch_outage_weather.py`, `build_outage_v4.py`, `build_zone_map.py`; `load_data.py` reads `data_v3` |
| `docs/` | formulation: `nyiso_storage_planning.pdf` (base) and one document per option |
| `slides/` | figures and icons of the presentation |
| `results/` | written by the runs, not in git |

## Quick start

```bash
pip install -r requirements.txt
python -m model.final --list                                         # the case sets
python -m model.final final --horizon 2030-01-27 2 --solver highs    # two-day test without Gurobi
python -m model.final                                                # the final comparison, full year, Gurobi
```

See `model/README.md` for the outputs and `model/OPTIONS.md` for the options.

## Rebuilding the data

Everything needed is in `data_raw/`:

```bash
pdftotext -layout data_raw/nyiso/2026-Gold-Book-Public.pdf data_raw/local/gb26.txt
python scripts/parse_gb26.py      data_raw/local/gb26.txt data_raw/data_gb26_parsed/gb26_units.csv
python scripts/parse_gb26_iv1a.py data_raw/local/gb26.txt data_raw/data_gb26_parsed/gb26_iv1a.csv
python scripts/parse_gb26_iv7.py  data_raw/local/gb26.txt data_raw/data_gb26_parsed/gb26_iv7.csv
python scripts/parse_gb26_iii3.py data_raw/local/gb26.txt data_raw/data_gb26_parsed
python scripts/build_data_v3.py          # sources -> data_raw/data_v3
python scripts/aggregate_generators.py   # representative generators -> data_raw/data_v3/GenAgg_v3.xlsx
python scripts/build_data_v4.py          # data_raw/data_v3 -> data_v4 (model inputs)
python scripts/build_reserve_v4.py       # data_v4/Reserve_v4.xlsx
python scripts/build_largeload_v4.py     # data_v4/LargeLoad_v4.xlsx
python scripts/build_outage_v4.py        # data_v4/Outage_v4.xlsx (weather files are in data_raw/weather)
```

## Working together

- `main` always holds data and code that run. Work on a branch (`data/<topic>`, `model/<topic>`) and open a pull request.
- Change data by editing the build script and rebuilding, not by hand-editing the xlsx;
  the csv copies in `data_raw/data_v3/csv/` then show the change in the PR diff.
- A new modeling option goes in a new file in `model/modelingoption/` and becomes a switch in `model/final.py`.
- Files over ~50 MB (e.g. multi-year hourly data) go in `data_raw/` or Git LFS, not plain git.

Requirements: Python 3.10+, `pandas`, `numpy`, `openpyxl`; the models also need `scipy`, `gurobipy` and `matplotlib` (`pip install -r requirements.txt`).

## Sharing results

`results/` is not in git. `python scripts/pack_results.py results/CASES_...` copies the small files of a case set (tables, hourly NYCA and zone results, line flows; about 7 MB per full-year case) into `results_share/`, which can be committed. The figures can be drawn again from the copy with `python -m model.plot_results results_share/CASES_...`.
