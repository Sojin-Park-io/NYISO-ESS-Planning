# model/ — planning models

| file | what |
|---|---|
| `config.py` | all run settings (`DEFAULTS`). Values marked [A] are assumptions the team still has to agree. |
| `inputs.py` | reads `data_v4` (model inputs only) and builds the arrays (zones x hours, generators x hours, ...) |
| `deterministic.py` | Step 1: deterministic siting and sizing for one scenario over 8760 hours |
| `plot_siting.py` | NYISO zonal map of the result (new MW, duration, MWh per zone; congested links). Runs automatically after every solve |

The model reads only `data_v4/` (see `data_v4/README.md`; sources in `data_v4/DataSources_v4.xlsx`). `data_v4` is cut from
`data_v3` by `scripts/build_data_v4.py`. Representative generators (`GenData_v4` Generators) come from
`data_v3/GenAgg_v3.xlsx`, built by `scripts/aggregate_generators.py`. After changing `data_v3`, run both scripts again.

## Run

```bash
pip install -r requirements.txt gurobipy           # Gurobi needs a licence (academic licences are free)
python -m model.deterministic                      # S1, full year, Gurobi
python -m model.deterministic --scenario S4        # another winter scenario
python -m model.deterministic --horizon 2030-01-20 14   # quick two-week test
python -m model.deterministic --solver highs       # no Gurobi licence (pip install highspy); slower
python -m model.deterministic --no-new-storage     # baseline without new storage
python -m model.deterministic --exclude-zones J    # counterfactual: no new storage in J
```

Or from Python / Spyder:

```python
from model.config import DEFAULTS
from model.deterministic import run
X, sol, info, out_dir = run(dict(DEFAULTS, scenario="S3", n_max_sites=4))
```

Each run writes `results/DET_<scenario>_<tag>_<time>/` (git-ignored):
`summary.txt` (costs, siting, checks), `siting.csv`, `line_util.csv`, `zone_hourly.csv.gz`, `gen_hourly.csv.gz`,
`line_flow.csv.gz`, `run.json`, and the map `siting_map.png` / `.pdf`.

## Siting map

Drawn automatically at the end of every run (`siting_map.png` / `.pdf` in the run folder). To redraw or compare runs:

```bash
python -m model.plot_siting results/DET_S4_...                                   # one run -> <run>/siting_map.png
python -m model.plot_siting results/DET_S1_... results/DET_S2_... results/DET_S3_... results/DET_S4_... --out results/compare.png
python -m model.plot_siting results/DET_S4_... --style schematic                 # box diagram instead of the map
```

- Base map: NYISO zones A-K from `data_raw/gis/nyiso_zones_approx.geojson`. NYISO publishes no zone boundary file,
  so `scripts/build_zone_map.py` merges county outlines by zone (borders approximate; display only).
- Bubble area = new power (MW, same scale in every panel), colour = duration (2-10 h), label = MW | h | MWh.
  Small downstate zones (H, I, J, K) and B get a callout with a leader line.
- Grey note = policy goal and existing storage. Links: width = limit; orange = at >= 95 % of the limit in >= 10 % of
  hours (listed bottom left with that share).

## What the deterministic model contains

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
- all costs are in 2023 US dollars (CPI-U conversion, `data_v3` GenData sheet `DollarYear`).
- generator costs use one constant 2030 fuel price per region (NYISO 2023-2042 Outlook forecast, annual mean) for every hour; no seasonal or storm price spikes.
