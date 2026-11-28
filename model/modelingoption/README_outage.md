# Model with all switches and the cold-weather outage cases (`stochastic_outage.py`)

One model in which every extension is a switch. Nothing existing is changed: the other models, case files and `data_v4`
workbooks are as before.

| switch (in `OUTAGE_DEFAULTS`) | values | what it does |
|---|---|---|
| `cold_outage` | `True` / `False` | cold-weather generator outages |
| `cold_outage_scope` | `"event"` / `"winter"` | `event`: only inside the cold-event windows of S2, S3, S4. `winter`: every hour of December-February, all scenarios |
| `cold_outage_scale` | `1.0` | multiplies the outage increment (sensitivity) |
| `reserves`, `reserve_price_scale` | `True` / `False`, `1.0` | locational operating reserves (`README_reserve.md`) |
| `large_load_share`, `large_load_flexible_price` | `0 ... 1`, `None` / `1000` | additional large loads (`README_largeload.md`) |
| `re_sheet` | `"RE_2030"` / `"RE_2030_CLCPA"` | renewable build |
| `voll_usd_per_mwh` | `None` (10,000) or a number | value of lost load |
| `goal_statewide_mw` | `"data"` (3,000) / `None` | storage target |

All off = `model.basic.stochastic`. `cold_outage=False` = `model.modelingoption.stochastic_largeload`.

| new file | what |
|---|---|
| `data_v4/Outage_v4.xlsx` | outage rate table, NYISO design temperatures, hourly temperature of every scenario (written by `scripts/build_outage_v4.py`) |
| `docs/nyiso_storage_planning_outage.tex` / `.pdf` | formulation |
| `model/modelingoption/outage_inputs.py` | reads `Outage_v4.xlsx` and computes the derating |
| `model/modelingoption/stochastic_outage.py` | the model with all switches |
| `model/modelingoption/cases_outage.py` | case sets |
| `scripts/fetch_outage_weather.py`, `data_raw/weather/` | download of the temperatures, and the downloaded files |

## What the outage switch does

In the hours it applies, the capability of every thermal and nuclear generator is multiplied by `1 - increment`.
No variable or constraint is added, so the run time is about that of the model without outages.

- **Increment** = forced outage rate at the temperature of the generator's zone minus the rate at 10 deg C. Only the
  cold-weather part is added: the model has no outages in normal weather either.

| temperature | combined cycle | combustion turbine | steam turbine | diesel | nuclear |
|---|---|---|---|---|---|
| 0 deg C | 0.8 % | 1.0 % | 0.7 % | 1.3 % | 0 |
| -5 deg C | 2.2 % | 3.0 % | 1.7 % | 3.4 % | 0 |
| -10 deg C | 5.6 % | 7.8 % | 2.8 % | 6.7 % | 0 |
| -15 deg C and below | 12.3 % | 17.9 % | 4.9 % | 10.9 % | 0 |

- **Expected value:** a representative generator stands for several units, so it loses the expected share of its capability.
- **Temperature:** one point per zone, ERA5 reanalysis. Outside the event windows, the 2021 temperature of the same hour
  (2021 is the weather year of the load, wind and solar shapes). Inside the window of S2 the observed temperatures of
  Winter Storm Elliott (December 2022), inside the windows of S3 and S4 those of the January-February 2026 cold, placed on
  the 2030 calendar the same way as the load envelope.
- **Shift to the NYISO percentile:** the event temperatures are shifted by one constant per zone so that the coldest day
  of the event has the NYISO temperature of the NYCA winter peak day (2026 Gold Book Table I-20): 99th percentile for
  S2 and S4, baseline for S3. That matches the demand, whose peak was set to the forecast of the same percentile.

## Assumptions to review

- The outage rate table is the file `gen_temp_FOR.csv` of the NYgrid-python data set. Its temperatures are read as deg C.
  It is not a NYISO statistic; its original source should be confirmed before it is published.
- Below -15 deg C, the coldest row of the table, the -15 deg C value is held. The shifted temperatures go down to about -30 deg C.
- The expected value understates the worst hours: real cold-weather outages are lumpy and correlated.
- Cold-weather outages of gas units are partly fuel failures, which the winter fuel limit of zones F-K already represents.
  In fuel-limit hours the fuel caps usually bind before the capability, so the outages act mostly in zones A-E.
- With the default scope `event`, S1 is not derated although its peak day is as cold as a baseline peak day. `winter`
  derates every scenario.

## Run

```bash
python scripts/fetch_outage_weather.py       # only to download the temperatures again (files are in data_raw/weather)
python scripts/build_outage_v4.py            # only after changing the outage data
python -m model.modelingoption.stochastic_outage                                    # outage in the event windows, reserves on
python -m model.modelingoption.stochastic_outage --outage-scope winter
python -m model.modelingoption.stochastic_outage --large-load 0.25 --flexible-price 1000
python -m model.modelingoption.stochastic_outage --no-reserves --no-goal --voll 50000 --re-sheet RE_2030_CLCPA
python -m model.modelingoption.stochastic_outage --vss --horizon 2030-01-15 28      # four-week test
python -m model.modelingoption.cases_outage outage        # outage off / event / winter, with and without the 3 GW target (6 cases)
python -m model.modelingoption.cases_outage switches      # reserves off/on x large load 0/25 % x outage off/on (8 cases)
python -m model.modelingoption.cases_outage outage_re     # firm_2030 / clcpa_2030 x outage off/on (4 cases)
python -m model.modelingoption.cases_outage outage_voll   # outage on, no target, value of lost load 10k / 25k / 50k / 75k (4 cases)
```

```python
from model.modelingoption.stochastic_outage import OUTAGE_DEFAULTS, run
Xs, sol, info, out_dir = run(dict(OUTAGE_DEFAULTS, cold_outage_scope="winter", vss=True))

from model.modelingoption.cases_outage import run_cases_outage, CASE_SETS_OUTAGE
table, zones, out_dir = run_cases_outage(CASE_SETS_OUTAGE["outage"], name="outage")
table, zones, out_dir = run_cases_outage({                           # any combination of the switches
    "CLCPA, outage, LL 25%, VOLL 25k, no target": dict(re_sheet="RE_2030_CLCPA", large_load_share=0.25,
                                                     large_load_flexible_price=1000, voll_usd_per_mwh=25000, goal_statewide_mw=None),
    "same without outage": dict(cold_outage=False, re_sheet="RE_2030_CLCPA", large_load_share=0.25,
                                large_load_flexible_price=1000, voll_usd_per_mwh=25000, goal_statewide_mw=None),
}, name="my_cases")
```

## Results

`results/STOEXT_<scenarios>_<res|nores>-LL<share>-OUT<scope|off>_<time>/` holds the files of a large-load run plus:

| file | content |
|---|---|
| `summary.txt` | first the capability lost to the cold by scenario, then the report of `stochastic_largeload` for the same run |
| `scenarios.csv` | adds hours derated, mean and maximum MW lost (total, zones A-E, zones F-K), coldest temperature |
| `outage_hourly_<S>.csv.gz` | per derated hour and zone: temperature and MW lost |
| `run.json` | adds `outage` |

`cases_outage` writes `summary.csv` (with the switch columns), `storage_by_zone.csv`, `summary.txt`, `switches.txt` and
`siting_compare.png` to `results/CASES_<name>_<time>/`.

## Checks made

HiGHS, short horizons (the container has only a size-limited Gurobi licence).

- All switches off, S1-S4, 3 days from 2030-01-20: 2,090,268,208 $/yr, the same as `model.basic.stochastic`.
- Outage on, 4 days from 2030-01-27: optimal; objective recomputed from the solution matches (2.5e-16). Capability lost
  peaks at 2,641 MW in S2 and S4 (424 MW in zones A-E, 2,217 MW in zones F-K) and 1,575 MW in S3; S1 is not derated.
- `python -m model.modelingoption.cases_outage outage --horizon 2030-01-28 2`: six cases run and all files are written. With `winter`,
  S1 loses up to 1,674 MW.
- Not run here: any full-year case.
