# Model with operating reserves (`stochastic_reserve.py`)

An extension of the stochastic model. Nothing existing is changed: `deterministic.py`, `stochastic.py`, `cases.py`,
`inputs.py` and the other `data_v4` workbooks are as before, and the base models still run the same way.

| new file | what |
|---|---|
| `data_v4/Reserve_v4.xlsx` | all inputs the extension adds (written by `scripts/build_reserve_v4.py`) |
| `docs/nyiso_storage_planning_reserve.tex` / `.pdf` | formulation of the extension |
| `model/modelingoption/reserve_inputs.py` | reads `Reserve_v4.xlsx` into arrays |
| `model/modelingoption/stochastic_reserve.py` | the model: `stochastic.py` plus reserve variables, requirements and shortage pricing |
| `model/modelingoption/cases_reserve.py` | case sets for the reserve model, same comparison files as `cases.py` |
| `data_raw/nyiso/reserves/` | the two NYISO source documents |

## What is added

- **Product:** the NYISO 30-minute total reserve. The 10-minute products are in `Reserve_v4.xlsx` for reference but not in
  the model (hourly steps, no unit commitment).
- **Regions:** NYCA (A-K), EAST (F-K), SENY (G-K), NYC (J), LI (K). They are nested. NYISO sets no requirement per zone.
- **Requirement (MW):** NYCA 2,620, EAST 1,200, NYC 1,250 in every hour; SENY 1,300 / 1,550 / 1,800 and LI 270 / 405 / 540
  by hour of the day. The LI hours are an assumption (NYISO posts only the range).
- **Who provides reserve:** gas, dual-fuel and oil generators (unused capability), batteries and pumped storage (unused
  discharge power with one hour of energy behind it). Nuclear, "other" and renewables provide none.
- **Fuel:** in the hours of the winter fuel limit, output + reserve of the gas / oil generators in zones F-K stays under
  the fuel caps. A generator without fuel is no reserve.
- **Shortage price:** the NYISO Operating Reserve Demand Curves (Rate Schedule 4, Section 15.4.7): NYCA 40 to 750 $/MWh in
  nine steps, EAST 40, SENY 500, NYC 25, LI 25 $/MWh. The prices of nested regions add up.
- **Tie-break:** 0.01 $/MWh on storage discharge, so that the model curtails free energy instead of charging and
  discharging in the same hour. It does not change the investment.

## Run

```bash
python scripts/build_reserve_v4.py                           # only after changing the reserve data
python -m model.modelingoption.stochastic_reserve                           # S1-S4, full year, Gurobi
python -m model.modelingoption.stochastic_reserve --horizon 2030-01-15 28   # four-week test
python -m model.modelingoption.stochastic_reserve --vss                     # also EEV and VSS
python -m model.modelingoption.stochastic_reserve --no-goal                 # without the 3,000 MW target
python -m model.modelingoption.stochastic_reserve --no-reserves             # requirements off: gives the result of model.basic.stochastic
python -m model.modelingoption.stochastic_reserve --reserve-price-flat 10000    # every MW of reserve shortage at 10,000 $/MWh
python -m model.modelingoption.stochastic_reserve --scenarios S4            # one scenario: the deterministic model with reserves
python -m model.modelingoption.cases_reserve reserve                        # five cases: no reserves / NYISO curves / shortage at VOLL
python -m model.modelingoption.cases_reserve re                             # firm_2030 vs clcpa_2030 with reserves
```

```python
from model.modelingoption.stochastic_reserve import RESERVE_DEFAULTS, run
Xs, sol, info, out_dir = run(dict(RESERVE_DEFAULTS, vss=True))

from model.modelingoption.cases_reserve import run_cases_reserve, CASE_SETS_RESERVE
table, zones, out_dir = run_cases_reserve(CASE_SETS_RESERVE["reserve"], name="reserve")
```

Settings are in `RESERVE_DEFAULTS` (`stochastic_reserve.py`): `reserves`, `reserve_price_scale`, `reserve_price_flat`,
`storage_throughput_cost`, and `mip_gap = 1e-4`. All settings of `config.DEFAULTS` apply too.

## Results

`results/STORES_<scenarios>_<res|nores>_<time>/` holds the files of a stochastic run plus:

| file | content |
|---|---|
| `summary.txt` | first the totals with the reserve terms and the reserve tables, then the energy part in the layout of `stochastic.py` |
| `scenarios.csv` | the base columns plus reserve shortage (cost, MWh, hours, MWh by region) and who holds the reserve in fuel hours |
| `reserve_by_area.csv` | per scenario and region: requirement, MWh short, hours short, peak MW short, cost |
| `reserve_hourly_<S>.csv.gz` | per hour: requirement and shortage of each region, battery reserve of each zone |
| `run.json` | adds `reserve` (shortage cost and MWh by region, new storage inside each region) |

The total objective is energy part + reserve shortage + tie-break; `summary.txt` checks that sum against the solver.

## Checks made

- `--no-reserves` on S1-S4, 7 days from 2030-01-20 (HiGHS): 2,315,609,074 $/yr, the same as `model.basic.stochastic`.
- Reserves on, same horizon: optimal, total objective recomputed from the solution matches.
- The full year with reserves has not been run here (it needs a full Gurobi licence). The model has about a quarter more
  variables than `model.basic.stochastic`.

## Limits

Hydro provides no reserve (the NYCA shortage is overstated); reserve is counted by region, without checking that it can
be delivered inside the region; no start-up time or ramp limit; Thunderstorm Alerts, Supplemental Reserves and Scarcity
Reserve Requirements are not modelled; demand curve prices are nominal tariff values, the other costs 2023 dollars.
