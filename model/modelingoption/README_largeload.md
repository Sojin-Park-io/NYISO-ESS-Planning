# Model with switches and the large-load cases (`stochastic_largeload.py`)

One model in which every extension is a switch, so any combination can be compared. Nothing existing is changed:
`deterministic.py`, `stochastic.py`, `stochastic_reserve.py`, `cases.py`, `cases_reserve.py` and the other `data_v4`
workbooks are as before.

| switch (in `LARGELOAD_DEFAULTS`) | values | what it does |
|---|---|---|
| `reserves` | `True` / `False` | locational operating reserves (`README_reserve.md`) |
| `large_load_share` | `0`, `0.25`, `0.5`, `1.0` (any share) | adds that share of the requested large loads to the demand |
| `large_load_flexible_price` | `None` / `1000` | `None`: flexible load is like any other load (value of lost load). A number: it can be reduced at that $/MWh |
| `cold_outage` | `False` | reserved for cold-weather generator outages; not built yet, `True` stops with a message |

All off = `model.basic.stochastic`. Only `reserves` on = `model.modelingoption.stochastic_reserve`.

| new file | what |
|---|---|
| `data_v4/LargeLoad_v4.xlsx` | the additional large loads, separate from `DemData_v4` (written by `scripts/build_largeload_v4.py`) |
| `docs/nyiso_storage_planning_largeload.tex` / `.pdf` | formulation of the large-load extension |
| `model/modelingoption/largeload_inputs.py` | reads `LargeLoad_v4.xlsx` |
| `model/modelingoption/stochastic_largeload.py` | the model with switches |
| `model/modelingoption/cases_largeload.py` | case sets, same comparison files as `cases.py` |
| `data_raw/nyiso/largeload/` | NYISO Power Trends 2026 and the source notes |

## Which loads are added

- `DemData_v4` is the NYISO baseline forecast. It already contains the large loads NYISO expects: 1,908 MW in winter
  2030-31 (2026 Gold Book Table I-14). About 700 MW of that is in service by winter 2026-27; the rest is growth NYISO
  expects by 2030.
- The Gold Book lists 48 load interconnection requests (Table IV-7, queue of 2026-03-15), all with a proposed in-service
  date up to 2030. 14 carry note 2 ("included in Table I-14") and are left out. **The other 34 are added: 9,708 MW in winter,
  9,773 MW in summer.**
- All 48 rows were checked against the Gold Book PDF (zone, summer MW, winter MW, date, note 2).

| zone | A | C | D | E | F | H | NYCA |
|---|---|---|---|---|---|---|---|
| requests added | 7 | 7 | 4 | 8 | 6 | 2 | 34 |
| winter MW at 100 % | 1,775 | 1,110 | 2,455 | 2,843 | 375 | 1,150 | 9,708 |
| already in the baseline, winter MW | 440 | 180 | 435 | 65 | 0 | 0 | 1,908 (with B, G, K) |

Cross-check: NYISO's "Large Loads by Forecast" table gives 12,663 MW for all loads and 2,937 MW for the baseline, a
difference of 9,726 MW. These are requests, not commitments: NYISO did not put them into its baseline forecast.

## Assumptions (sheet `Parameters`)

- **Flat shape:** the added load runs at its requested MW in every hour (summer MW May-October, winter MW November-April).
- **Flexible share 0.35** in every zone: the Gold Book ratio of flexible load (675 MW) to baseline large loads (1,908 MW).
- **Flexible price 1,000 $/MWh** in the "cheap" case.
- **Fuel tiers are not moved by the added load:** the hours and caps of the winter fuel limit stay those of the baseline demand.
- No new generation or transmission is built for the new loads. At 100 % the system is short in many hours; the result
  shows the size of the gap, not a plan.

## Run

```bash
python scripts/build_largeload_v4.py                                   # only after changing the large-load data
python -m model.modelingoption.stochastic_largeload --large-load 0.5                  # 50 %, flexible load like other load, reserves on
python -m model.modelingoption.stochastic_largeload --large-load 0.5 --flexible-price 1000
python -m model.modelingoption.stochastic_largeload --large-load 1.0 --no-reserves
python -m model.modelingoption.stochastic_largeload --large-load 0.25 --no-goal --vss
python -m model.modelingoption.stochastic_largeload --large-load 0.5 --horizon 2030-01-15 28    # four-week test
python -m model.modelingoption.cases_largeload largeload            # 0 / 25 / 50 / 100 %  x  flexible like other load / at 1,000 $/MWh (7 cases)
python -m model.modelingoption.cases_largeload largeload_reserve    # reserves off / on  x  large load 0 / 50 % (4 cases)
python -m model.modelingoption.cases_largeload largeload_notarget   # 0 / 25 / 50 / 100 % without the 3 GW target (4 cases)
```

```python
from model.modelingoption.stochastic_largeload import LARGELOAD_DEFAULTS, run
Xs, sol, info, out_dir = run(dict(LARGELOAD_DEFAULTS, large_load_share=0.5, large_load_flexible_price=1000))

from model.modelingoption.cases_largeload import run_cases_largeload, CASE_SETS_LARGELOAD
table, zones, out_dir = run_cases_largeload(CASE_SETS_LARGELOAD["largeload"], name="largeload")
table, zones, out_dir = run_cases_largeload({                      # any combination of the switches
    "reserves off, LL 25%": dict(reserves=False, large_load_share=0.25),
    "reserves on,  LL 25%": dict(reserves=True, large_load_share=0.25),
}, name="my_cases")
```

## Results

`results/STOLL_<scenarios>_<res|nores>-LL<share>[-flex<price>]_<time>/` holds the files of a reserve run plus:

| file | content |
|---|---|
| `summary.txt` | first the totals, the added load by zone and the flexible / firm load not served; then the report of the reserve model for the firm part |
| `scenarios.csv` | adds large load MW, flexible load reduced (MWh, hours, peak MW, cost) and firm unserved demand |
| `largeload_hourly_<S>.csv.gz` | per hour and zone: added load and flexible load reduced |
| `run.json` | adds `switches` and `largeload` |

In these files unserved demand, EUE and the load-shedding cost are **firm load only**. Flexible load that was reduced is
reported separately, and the demand columns are net of it.

`cases_largeload` writes `summary.csv` (with the switch, large-load and reserve columns), `storage_by_zone.csv`,
`summary.txt`, `largeload.txt` and `siting_compare.png` to `results/CASES_<name>_<time>/`.

## Checks made

HiGHS, short horizons (the container has only a size-limited Gurobi licence).

- All switches off, S1-S4, 3 days from 2030-01-20: 2,090,268,208 $/yr, the same as `model.basic.stochastic`.
- 50 % large load with flexible load at 1,000 $/MWh, 3 days from 2030-01-27: optimal; the total objective recomputed from
  the solution matches (1.5e-16); flexible load is reduced before firm load is shed.
- `python -m model.modelingoption.cases_largeload largeload_reserve --horizon 2030-01-27 2`: four cases run and all files are written.
- Not run here: any full-year case.
