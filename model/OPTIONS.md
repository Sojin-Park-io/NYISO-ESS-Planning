# Options of the final model, and how to write a case

`model/final.py` has three parts you edit:

1. `OPTIONS`: every modeling option with its default value.
2. `CASE_SETS`: named groups of cases. A case is a name and the options that differ from `OPTIONS`.
3. `MY_CASES` and `RUN_SET`: your own cases, and the set that runs when you start the file.

Nothing else needs to be changed to run a new combination.

## 1. Writing a case

A case is one line: a name, and a `dict` with only the options you want to change.

```python
MY_CASES = {
    "base": {},                                                     # all defaults
    "CLCPA, no target": dict(re_sheet="RE_2030_CLCPA", goal_statewide_mw=None),
    "large load 25% with cold outage": dict(large_load_share=0.25, cold_outage=True),
    "cheap storage, limit on unserved energy": dict(ess_cost_scale=0.5, goal_statewide_mw=None,
                                                    reliability_by="scenario", reliability_value=0.5),
}
```

Run them:

| where | how |
|---|---|
| Anaconda Prompt, in the project folder | `python -m model.final my` |
| Spyder | open `model/final.py`, set `RUN_SET = "my"`, press F5 |
| Spyder console | `from model.final import run_cases, MY_CASES` then `run_cases(MY_CASES, name="my")` |
| one case only | `from model.final import run` then `run(dict(large_load_share=0.25))` |

A sweep over one option is a one-line loop:

```python
CASE_SETS["flex_price"] = {f"flexible at {p} $": dict(large_load_share=0.5, large_load_flexible_price=p) for p in (500, 1000, 2000, 5000)}
```

To change an option for every case of a set without editing the file:

```bash
python -m model.final final --set cold_outage=True --set reserve_price_scale=3
```

A misspelled option stops the run before anything is solved and names the option.

## 2. The options

### Future the system is planned for

| option | default | values | meaning |
|---|---|---|---|
| `re_sheet` | `"RE_2030"` | `"RE_2030"`, `"RE_2030_CLCPA"` | renewable build: firm projects, or the CLCPA-level build |
| `large_load_share` | `0.0` | 0 to 1 (used so far: 0, 0.25, 0.5, 1) | share of the requested large loads (9,708 MW in winter at 1.0) that is realised |
| `large_load_flexible_price` | `1000.0` | $/MWh, or `None` | price of reducing flexible large load; `None` = same as other load (the cost of unserved energy) |
| `large_load_flexible_share` | `None` | 0 to 1, or `None` | flexible part of the large loads; `None` = data (0.35) |
| `scenarios` | `None` | e.g. `("S1", "S4")` | winter scenarios; `None` = S1 to S4 |
| `probabilities` | `None` | e.g. `{"S1": .45, "S2": .15, "S3": .20, "S4": .20}` | `None` = data (0.55 / 0.15 / 0.20 / 0.10) |

### Storage investment

| option | default | values | meaning |
|---|---|---|---|
| `goal_statewide_mw` | `"data"` | `"data"`, a number, `None` | storage target: `"data"` = 3,000 MW of new storage; `None` = no target |
| `ess_cost_scale` | `1.0` | > 0 | one ratio on the whole storage cost (power and energy) |
| `duration_max_h` | `None` | hours, or `None` | longest duration of new storage; `None` = data (10 h) |
| `duration_min_h` | `None` | hours, or `None` | shortest duration of new storage; `None` = data (2 h). Set both to the same value to fix the duration |
| `x_min_mw` | `50.0` | MW | smallest new installation in a zone |
| `x_max_by_zone` | `None` | e.g. `{"J": 1000}` | upper limit of new storage in the listed zones |
| `exclude_zones` | `()` | e.g. `("J", "K")` | zones without new storage |
| `no_new_storage` | `False` | `True` / `False` | reference run without investment |

### Operating reserves

| option | default | values | meaning |
|---|---|---|---|
| `reserves` | `True` | `True` / `False` | NYISO 30-minute reserve requirements in five areas, shortage priced with the NYISO demand curves |
| `reserve_price_scale` | `1.0` | > 0 | multiplies the shortage prices (3 stands for all three NYISO reserve products) |
| `reserve_price_flat` | `None` | $/MWh | one price for every MW short instead of the curves |

### Cold-weather generator outages

| option | default | values | meaning |
|---|---|---|---|
| `cold_outage` | `False` | `True` / `False` | thermal capability falls with temperature |
| `cold_outage_scope` | `"event"` | `"event"`, `"winter"` | in the cold-event windows only, or December to February |
| `cold_outage_scale` | `1.0` | >= 0 | multiplies the outage rates |

### Limit on unserved energy

| option | default | values | meaning |
|---|---|---|---|
| `reliability_by` | `None` | `None`, `"scenario"`, `"expected"`, `"zone"`, `"zone_scenario"` | what the limit applies to; `None` = no limit |
| `reliability_kind` | `"fraction"` | `"fraction"`, `"percent"`, `"mwh"` | fraction of the same case without a limit (solved first, so the case takes twice as long), percent of demand, or MWh per year |
| `reliability_value` | `0.5` | number | the fraction, percent or MWh |

Usually combined with `goal_statewide_mw=None`, so that the limit and not the target decides the investment.

### Cost of unserved energy

| option | default | values | meaning |
|---|---|---|---|
| `voll_usd_per_mwh` | `None` | $/MWh | `None` = data (10,000 $/MWh) |

### Run

| option | default | values | meaning |
|---|---|---|---|
| `horizon` | `None` | e.g. `("2030-01-27", 2)` | `None` = full year. A short horizon is for testing only: costs are scaled to a year and are not results |
| `solver` | `"gurobi"` | `"gurobi"`, `"highs"` | HiGHS solves a few days at most |
| `mip_gap` | `1e-4` | | keep it: a looser gap gave wrong small builds |
| `plots` | `True` | `True` / `False` | draw the figures after each case |

Options of the base model that are not listed in `OPTIONS` (see `model/basic/config.py`) can also be used in a case.

## 3. What comes out

Every case: `results/<run folder>/` with `summary.txt`, `decision_variables.xlsx`, `data/`, `figures/`.
Every case set: `results/CASES_<name>_<time>/` with `summary.csv`, `options.txt`, `decision_variables_cases.xlsx`, `figures/`.
Details in `model/README.md` and `model/README_plots.md`.

To draw the figures again later (for example for a result folder made before this file existed):

```bash
python -m model.plot_results results/<run or CASES folder>
```

## 4. Not in the final code

The value of the stochastic solution (VSS) is not computed here. Use
`python -m model.modelingoption.cases_outage <set> --vss` for cases without a limit on unserved energy.
