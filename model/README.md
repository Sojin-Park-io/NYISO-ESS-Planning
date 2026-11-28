# model/ — the storage planning model

```
model/
├── final.py            THE FINAL CODE: all modeling options as switches, case sets, results, decision variables, figures
├── OPTIONS.md          how to set options and write your own cases
├── plot_results.py     figures of a run or of a case set (final.py calls it automatically)
├── README_plots.md     what the result files and figures contain
├── basic/              base model: config, inputs, deterministic.py, stochastic.py (two-stage), cases, export, zone map
└── modelingoption/     one option per file, added to the base model: reserves, large loads, cold outages,
                        limit on unserved energy, storage cost ratio
```

## Run

```bash
pip install -r requirements.txt          # Gurobi needs a licence (academic licences are free)
python -m model.final                    # the final comparison: 8 cases, full year (about 10 to 20 minutes per case with Gurobi)
python -m model.final --list             # the case sets
python -m model.final esscost            # another case set
python -m model.final my                 # your own cases (MY_CASES in final.py)
python -m model.final final --horizon 2030-01-27 2 --solver highs     # two-day test without Gurobi: checks that it runs, not a result
```

In Spyder: open `model/final.py`, set `RUN_SET`, press F5. Or in the console:

```python
from model.final import run, run_cases
run(dict(re_sheet="RE_2030_CLCPA", large_load_share=0.5))
```

Options and how to write cases: `OPTIONS.md`.

## What a case writes

`results/<run folder>/` (git-ignored):

| file | content |
|---|---|
| `summary.txt` | the result in words and tables |
| `decision_variables.xlsx` | first-stage decisions by zone; numbers per scenario; yearly totals of the operating variables by zone, generator and line; the list of all variables |
| `data/` | the same sheets as csv (`dv_*.csv`), hourly values (`dispatch_<S>.csv.gz`, `zones_<S>.csv.gz`), every decision variable as an array (`variables_<S>.npz`, `variables_first_stage.npz`), `kpi.csv` |
| `figures/` | `investment_map`, `operation_year`, `operation_winter`, `event_mix`, `demand_unserved`, `kpi` as png and pdf |
| `options.json`, `run.json` | the options and the totals of the case |
| `siting.csv`, `*_hourly_<S>.csv.gz`, `line_flow_<S>.csv.gz`, ... | the detailed tables of the individual modules |

A case set also writes `results/CASES_<name>_<time>/`: `summary.csv`, `options.csv` / `options.txt`,
`decision_variables_cases.xlsx` (summary, options, first-stage decisions of all cases by zone) and `figures/`
(`cases_investment`, `cases_kpi`).

Reading every variable of a scenario:

```python
import numpy as np
v = np.load("results/<run>/data/variables_S4.npz")
v.files            # names: p, po, w, shed, f, ch, dis, e, ... (meaning and shape: sheet "variables" of the workbook)
v["dis"]           # battery discharge, zones x hours
```

## Formulation

`docs/nyiso_storage_planning.pdf` (base model) and one document per option (`docs/nyiso_storage_planning_<option>.pdf`).
