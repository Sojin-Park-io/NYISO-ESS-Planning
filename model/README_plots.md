# Figures of a run (`plot_results.py`)

```bash
python -m model.plot_results results/STORES_S1-S2-S3-S4_res_...        # all figures -> <run>/figures/
python -m model.plot_results results/STOLL_... --year-scenario S4       # scenario of the top panel of operation_year
python -m model.plot_results results/STO_... --winter 2030-01-15 2030-02-20
```

```python
from model.plot_results import plot_all
Xs, sol, info, out_dir = run(cfg)        # any of the models
plot_all(out_dir)
```

Works on the result folder of every model (deterministic, stochastic and all extensions): it reads `siting.csv`, `run.json`,
`zone_hourly_<S>.csv.gz` and `gen_hourly_<S>.csv.gz`, which they all write. Nothing is solved again. The existing
`plot_siting.py` (bubble map, drawn after every run) is unchanged.

| file in `<run>/figures/` | what |
|---|---|
| `investment_map.png` | two maps of the NYISO zones: new storage **power (MW)** and **energy (MWh)** as one bar per zone, stacked on the existing batteries. One scale per map; duration is printed with the energy |
| `operation_year.png` | top: generation mix of one scenario over the year (daily mean, GW), cold-event windows marked. Below: battery discharge (+) and charge (-) in **every hour of the year**, one row per scenario |
| `operation_winter.png` | hourly generation mix in the winter weeks, one row per scenario, the cold-event window of that scenario shaded |
| `event_mix.png` | what supplies the extra demand of a cold event: GWh by source inside the event window, minus the first scenario in the same hours |
| `mix_summary.csv` | the numbers: GWh by source per scenario, for the horizon, the event window, and the change against the first scenario |

Each figure is also saved as pdf.

- **Sources:** nuclear, wind + solar + hydro (one series: the model has one renewable series per zone), gas, oil (oil units and
  the oil output of dual-fuel units), other thermal, pumped storage, battery, unserved demand. Charging and pumping are drawn
  below zero, so the stack above the demand line equals the energy going into storage.
- **Pumped storage** is not in the result files; it is taken as the rest of the NYCA balance.
- **Cold-event window:** the hours in which the demand of a scenario differs from the first scenario.
- The colours are a fixed, colour-blind-checked order; do not recolour single series.
