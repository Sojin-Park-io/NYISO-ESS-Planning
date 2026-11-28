# Results in one format, and the figures (`export.py`, `plot_results.py`)

Every model of this repository (deterministic, stochastic, reserve, large load, cold outage, reliability) writes the
same files at the end of a run, and one command draws the same figures from them.

## 1. What every run saves: `<run>/data/`

Written by `model/basic/export.py`, called from the report of `deterministic.py` and `stochastic.py` (all extensions go
through `stochastic.report`, so they need no code of their own).

| file | content |
|---|---|
| `investment.csv` | first-stage decision variables by zone: built (0/1), power MW, energy MWh, duration, existing batteries and pumped storage, investment cost |
| `dispatch_<S>.csv.gz` | NYCA, every hour of scenario S: demand, unserved, flexible load reduced, generation by source (nuclear, gas, oil, other, renewables), curtailment, battery and pumped-storage charge / discharge / state of charge, winter fuel caps and the output counted against them, thermal capability |
| `zones_<S>.csv.gz` | the same by zone, plus net import |
| `kpi.csv` | one row per scenario and one row `expected`: see below |
| `kpi.json` | the same plus the totals of the run |

Numbers in `kpi.csv` (per year): generation and unserved cost, demand and peaks, unserved MWh / hours / largest hour,
flexible load reduced, GWh by source, curtailment, battery discharge / hours / full cycles / hours at full power,
pumped-storage discharge, hours with simultaneous charge and discharge (should be 0), hours with a fuel limit and
hours in which the gas cap or the gas + oil cap binds, lowest thermal capability (cold outage).

Folders made before this file existed have no `data/`. The figures still work for them (the series are rebuilt from
`zone_hourly` / `gen_hourly`), but only the main numbers are available. Run the case again to get all of them.

## 2. Drawing the figures

```
python -m model.plot_results results/STOEXT_...            one run       -> <run>/figures/
python -m model.plot_results results/CASES_outage_...      a case set    -> <cases>/figures/ and the figures of every case
```

or in Python (Spyder):

```python
from model.plot_results import plot_all
plot_all(out_dir)          # out_dir as returned by run(...) or run_cases...(...)
```

Options: `--year-scenario S4` (scenario of the top panel of `operation_year`), `--winter 2030-01-15 2030-02-20`.

### One run

| figure | shows |
|---|---|
| `investment_map` | one map, two bars per zone: new power (MW, blue) and new energy (MWh, orange) on top of the existing batteries (grey). Energy is drawn as MWh / 4: equal heights = a 4-hour battery, a lower orange bar = shorter |
| `investment_vs_planned`, `investment_map_vs_planned` | new storage of the model next to the proposed projects of the interconnection queue: bars by zone, and two maps side by side with one scale |
| `congestion_map`, `congestion_map_event` (+ `_<S>`) | the zone map with the links as pipes: width = limit, filled part and number = average loading (filled from the exporting zone), colour = share of hours at ≥ 95 % of the limit; next to it every link as a bar. `congestion_map` = whole year, `congestion_map_event` = only the cold-event period (same hours in every scenario). Each for the probability-weighted mean of the scenarios and for the scenario with the most unserved energy. Numbers in `line_congestion.csv`, `line_congestion_event.csv` |
| `reserve_sources` | runs with reserves: who holds the 30-minute reserve. Top: NYCA, every hour of the winter weeks, by source (gas-only units, oil-capable units, batteries, pumped storage), with requirement and shortage, for the scenario with the largest shortage. Below: average reserve held in every zone by source, whole year and cold-event period. The model has one reserve variable per zone and group, not per generator; when capacity is plentiful the split between sources is not unique. Numbers in `reserve_by_zone.csv` |
| `reserve_map`, `reserve_map_event` | zone map with one stacked bar per zone: average reserve held, by source. Next to it the five reserve regions (NYCA, EAST, SENY, NYC, LI): reserve held inside the region and shortage against the requirement. Whole year and cold-event period, probability-weighted mean of the scenarios. Numbers in `reserve_map*.csv`, `reserve_regions*.csv` |
| `reserve_requirement_map` | input data, not a result: the zone map with the five reserve regions outlined (one outline around all zones of a region) and the 30-minute requirement of each region, plus the requirement by hour of the day |
| `operation_year` | generation mix over the year (daily mean) and the battery in every hour, one row per scenario |
| `operation_winter` | hourly mix in the winter weeks, one row per scenario, cold-event window shaded |
| `event_mix` | what supplies the extra demand of a cold event (change against the first scenario, same hours) |
| `demand_unserved` | demand of all scenarios, unserved demand in every hour (and flexible load reduced), unserved energy by zone |
| `kpi` | the numbers of `kpi.csv`, one bar per scenario and one for the expectation |
| `mix_summary.csv` | GWh by source for the horizon and the event window |

### A case set

| figure | shows |
|---|---|
| `cases_investment` | one panel per case: power and energy by zone |
| `cases_kpi` | one panel per number, one bar per case: cost, storage, unserved energy, flexible load, reserve shortage, oil, curtailment, cycles, VSS |
| `reserve_map_<nn>_<case>`, `reserve_map_all`, `reserve_map_event_all` | the reserve maps of every case, and all cases on one sheet |
| `cases_kpi.csv` | the table behind it |

The run folders of the cases must still be next to the `CASES_...` folder (they are, unless moved).

## 3. Colours

Sources and scenarios have fixed colours in every figure (same order everywhere); do not recolour single series.
