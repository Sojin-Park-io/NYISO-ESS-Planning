# model/ — planning models

| file | what |
|---|---|
| `config.py` | all run settings (`DEFAULTS`). Values marked [A] are assumptions the team still has to agree. |
| `inputs.py` | reads `data_v4` (model inputs only) and builds the arrays (zones x hours, generators x hours, ...) |
| `deterministic.py` | deterministic siting and sizing for one scenario over 8760 hours (formulation document, Section 3) |
| `stochastic.py` | two-stage stochastic siting and sizing for the four winter scenarios, as the deterministic equivalent (Section 4) |
| `cases.py` | runs a set of named cases of the stochastic model and saves one comparison (summary table, storage by zone, maps) |
| `plot_siting.py` | NYISO zonal map of the result (new MW, duration, MWh per zone; congested links). Runs automatically after every solve |

The model reads only `data_v4/` (see `data_v4/README.md`; sources in `data_v4/DataSources_v4.xlsx`). `data_v4` is cut from
`data_raw/data_v3` by `scripts/build_data_v4.py`. Representative generators (`GenData_v4` Generators) come from
`data_raw/data_v3/GenAgg_v3.xlsx`, built by `scripts/aggregate_generators.py`. After changing `data_raw/data_v3`, run both scripts again.

## Run

```bash
pip install -r requirements.txt                    # includes gurobipy; Gurobi needs a licence (academic licences are free)
python -m model.basic.deterministic                      # S1, full year, Gurobi
python -m model.basic.deterministic --scenario S4        # another winter scenario
python -m model.basic.deterministic --horizon 2030-01-20 14   # quick two-week test
python -m model.basic.deterministic --solver highs       # no Gurobi licence (pip install highspy); slower
python -m model.basic.deterministic --no-new-storage     # baseline without new storage
python -m model.basic.deterministic --exclude-zones J    # counterfactual: no new storage in J
```

Or from Python / Spyder:

```python
from model.basic.config import DEFAULTS
from model.basic.deterministic import run
X, sol, info, out_dir = run(dict(DEFAULTS, scenario="S3", n_max_sites=4))
```

Each run writes `results/DET_<scenario>_<tag>_<time>/` (git-ignored):
`summary.txt` (costs, siting, checks), `siting.csv`, `line_util.csv`, `zone_hourly.csv.gz`, `gen_hourly.csv.gz`,
`line_flow.csv.gz`, `run.json`, and the map `siting_map.png` / `.pdf`.

## Stochastic model (`stochastic.py`)

Two-stage stochastic program of the formulation document (Section 4), solved as one MILP (the deterministic equivalent).

- **First stage, once:** `v_z`, `xP_z`, `xE_z` and the investment constraints. One investment serves all scenarios.
- **Second stage, once per scenario:** the operating variables and constraints of the deterministic model, with the demand
  of that scenario. The fuel hours and caps follow the demand, so they differ by scenario too. Everything else
  (generators, renewables, lines, storage parameters) is the same in every scenario.
- **Objective:** investment + expected operating cost, `sum_w pi_w * (generation + unserved demand at VOLL)`.
- **Scenarios and probabilities:** `DemData_v4` sheet `Scenarios` (S1 0.55, S2 0.15, S3 0.20, S4 0.10; the probabilities are
  assumptions). `scenarios` picks a subset and `probabilities` overrides them; both are rescaled to sum to 1.

The code is shared with the deterministic model: `deterministic.add_first_stage` and `deterministic.add_operation` build
the two stages, and `stochastic.build_model` calls `add_operation` once per scenario. With one scenario
(`--scenarios S1`) the stochastic model gives exactly the deterministic result.

```bash
python -m model.basic.stochastic                              # S1-S4, full year, Gurobi
python -m model.basic.stochastic --horizon 2030-01-15 28      # four-week test (covers the cold-event window)
python -m model.basic.stochastic --horizon 2030-01-20 7 --solver highs    # no Gurobi licence: one week at most
python -m model.basic.stochastic --vss                        # also EEV and VSS (two more solves)
python -m model.basic.stochastic --scenarios S1 S4            # two scenarios, probabilities rescaled to 0.846 / 0.154
python -m model.basic.stochastic --no-goal                    # without the 3,000 MW target: the economic build
python -m model.basic.stochastic --re-sheet RE_2030_CLCPA     # CLCPA renewable capacities
```

```python
from model.basic.config import DEFAULTS
from model.basic.stochastic import run
Xs, sol, info, out_dir = run(dict(DEFAULTS, vss=True, probabilities={"S1": 0.4, "S2": 0.2, "S3": 0.2, "S4": 0.2}))
```

Each run writes `results/STO_<scenarios>_<tag>_<time>/` (git-ignored):

| file | content |
|---|---|
| `summary.txt` | costs, siting, scenario table, EUE, VSS, checks |
| `siting.csv` | new storage by zone (same columns as the deterministic run, so `plot_siting` works) |
| `scenarios.csv` | per scenario: probability, winter peak demand (Dec-Feb; this is what differs between scenarios) and annual peak demand, generation and unserved-demand cost, unserved MWh and hours, curtailment, oil use, battery discharge, fuel-limit hours |
| `eue_by_zone.csv` | unserved energy by zone and scenario, and its expectation (EUE) |
| `line_util.csv` | share of hours at >= 95 % of the limit, weighted by the scenario probabilities |
| `zone_hourly_<S>.csv.gz`, `gen_hourly_<S>.csv.gz`, `line_flow_<S>.csv.gz` | hourly results of each scenario |
| `run.json`, `siting_map.png` / `.pdf` | settings and totals; the map |

**Evaluation metrics** (formulation document, Section 4.5)

- `EUE = sum_w pi_w * unserved energy_w`, by zone and by scenario. Always reported.
- `VSS = EEV - RP` with `--vss`. `RP` is the stochastic optimum. For `EEV` the deterministic model is solved on
  `vss_scenario` (S1, the typical winter), its investment is fixed, and all scenarios are operated with it.
  `RP` is known only within the MIP gap, `EEV` is exact (an LP). The summary flags a VSS that is smaller than the gap of `RP`;
  lower `mip_gap` in that case.

**Size.** A full-year run has four times the operating variables of the deterministic model (about 5.7 million variables and
3 million constraints), still with 11 binaries. With Gurobi (16 threads) the full year takes about 5 minutes, and about 10 minutes with `--vss`. HiGHS is for testing
only: four scenarios over 7 days take about 2 minutes, 28 days do not finish in 30 minutes. Every run prints the time of each step
(`time (s): ...` in `summary.txt`, `timing_s` in `run.json`) and the total time at the end. A short horizon scales the operating cost to a year
(x 8760 / hours), so a window around the cold event overstates the yearly cost of that event: use it to test, not to report.

## Comparing cases (`cases.py`)

Runs several cases of the stochastic model one after the other and writes one comparison. A case is a name and the
settings that differ from `config.DEFAULTS`.

```bash
python -m model.basic.cases re      # renewable build: firm_2030 (RE_2030) vs clcpa_2030 (RE_2030_CLCPA), each with and without the 3 GW target
python -m model.basic.cases voll    # value of lost load 10k ... 150k $/MWh without the target
python -m model.basic.cases re --horizon 2030-01-15 28    # quick test
```

```python
from model.basic.cases import run_cases, CASE_SETS
table, zones, out_dir = run_cases(CASE_SETS["re"], name="re")
table, zones, out_dir = run_cases({"S4 twice as likely": dict(probabilities={"S1": .45, "S2": .15, "S3": .20, "S4": .20})}, name="prob")
```

Every case is a normal stochastic run with its own `results/STO_...` folder. The comparison goes to
`results/CASES_<name>_<time>/`:

| file | content |
|---|---|
| `summary.csv` | one row per case: storage built, total / investment / generation / unserved-demand cost, EUE in total and by scenario, expected curtailment, oil use and battery discharge, EEV and VSS (with `vss=True`), gap, minutes, run folder |
| `storage_by_zone.csv` | new storage MW and MWh per zone for every case, next to the existing batteries and the projects of the interconnection queue (`data_raw/data_v3` ESSData `ESS_planned`, without the two STRP-selected projects that are already existing storage) |
| `summary.txt` | both tables as text (also printed at the end) |
| `siting_compare.png` / `.pdf` | the siting maps of all cases side by side |

`summary.csv` is rewritten after every case, so an interrupted set keeps the cases that finished.
Cases run with `mip_gap = 1e-4` instead of the default 0.5 %: when little storage is built, the default gap accepts
investments that cost more than building nothing.

## Siting map

Drawn automatically at the end of every run (`siting_map.png` / `.pdf` in the run folder). To redraw or compare runs:

```bash
python -m model.basic.plot_siting results/DET_S4_...                                   # one run -> <run>/siting_map.png
python -m model.basic.plot_siting results/DET_S1_... results/DET_S2_... results/DET_S3_... results/DET_S4_... --out results/compare.png
python -m model.basic.plot_siting results/DET_S4_... --style schematic                 # box diagram instead of the map
```

- Base map: NYISO zones A-K from `data_raw/gis/nyiso_zones_approx.geojson`. NYISO publishes no zone boundary file,
  so `scripts/build_zone_map.py` merges county outlines by zone (borders approximate; display only).
- Bubble area = new power (MW, same scale in every panel), colour = duration (2-10 h), label = MW | h | MWh.
  Small downstate zones (H, I, J, K) and B get a callout with a leader line.
- Grey note = policy goal and existing storage. Links: width = limit; orange = at >= 95 % of the limit in >= 10 % of
  hours (listed bottom left with that share).

## What the models contain

Both models have the same constraints; the stochastic model writes the operation once per scenario.

First stage (MILP): `v_z` binary siting, `xP_z`, `xE_z` Li-ion power and energy per zone

- `x_min * v_z <= xP_z <= x_max_z * v_z` (no `x_max` by default: a large constant; set `x_max_by_zone` to limit a zone), `tau_min * xP_z <= xE_z <= tau_max * xP_z`
- optional: number of sites, statewide goal (3 GW of new storage; existing and committed storage do not count), zonal goals (none by default)
- cost: `C_fix_z * v_z + c_P * xP_z + c_E * xE_z` (annualised, ESSData `ESS_cost_model`)

Operation (LP, every hour of the year)

- zonal balance: generation + renewables + line inflow - outflow + storage discharge - charge + shed = demand
- representative generators up to their seasonal capability (winter Nov-Apr / summer May-Oct); dual-fuel units
  split their output into gas and oil (oil at the higher oil cost)
- line limits by direction and season; interface groups (Central East + Marcy, UPNY-SENY, Zone A export, Zone K export)
- winter fuel availability (Dec-Feb, zones F-K): when NYCA load is above 96.25% of the baseline winter peak, gas output
  and gas + oil output are capped by the IRM 2027-28 tier (GenData `FuelAvailability`)
- renewables (`REData RE_2030`) can be curtailed at no cost
- batteries (existing + new, round trip 85%) and existing pumped storage (75%, 10 h), cyclic SOC
- load shedding at VOLL (10,000 $/MWh)

Not included (by decision): operating reserves, unit commitment / minimum output / ramps, imports, temperature.

## Checks printed after every run

objective recomputed from the solution, zones at > 80% of `x_max` (only when `x_max_by_zone` is set), hours with
simultaneous charge and discharge, zonal balance residual, hours where the fuel limit binds, line utilisation.

## Open assumptions to decide (config.py)

- `site_fixed_cost_usd_per_yr` (now 0: the siting binaries only act through `x_min`).
  Grid connection is already inside `c_P`, so `C_fix` should hold land / permitting only.
- all costs are in 2023 US dollars (CPI-U conversion, `data_raw/data_v3` GenData sheet `DollarYear`).
- generator costs use one constant 2030 fuel price per region (NYISO 2023-2042 Outlook forecast, annual mean) for every hour; no seasonal or storm price spikes.
