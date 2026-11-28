# Model with a limit on unserved energy (`stochastic_reliability.py`)

The reliability experiment proposed by Cihang, built as one more constraint on the existing models instead of a separate
implementation. It can be combined with every switch (reserves, large load, cold outage, renewable build, value of lost
load, storage target) and it is solved with Gurobi like the other models. Nothing existing is changed, and no new data
file is needed.

| new file | what |
|---|---|
| `docs/nyiso_storage_planning_reliability.tex` / `.pdf` | formulation |
| `model/modelingoption/stochastic_reliability.py` | the model: `stochastic_outage.py` plus the limit |
| `model/modelingoption/cases_reliability.py` | case sets |

## The limit

`U` = unserved firm demand in MWh per year (flexible large load that was reduced does not count).

| `reliability_by` | constraint |
|---|---|
| `None` | no limit |
| `"scenario"` | each scenario: `U_w <= cap_w` |
| `"expected"` | `sum_w pi_w U_w <= cap` |
| `"zone"` | each zone, in expectation: `sum_w pi_w U_z,w <= cap_z` |
| `"zone_scenario"` | each zone and scenario |

| `reliability_kind` | cap |
|---|---|
| `"fraction"` | `reliability_value` x the unserved energy of the same case solved **without** a limit (solved first, so two solves) |
| `"percent"` | `reliability_value` % of annual demand (of the scenario, the expectation, or the zone) |
| `"mwh"` | `reliability_value` MWh per year (a number, or a dict by scenario / zone) |

The default, `by="scenario"`, `kind="fraction"`, `value=0.5`, is Cihang's experiment: every scenario may leave at most
half of what it leaves unserved without a limit.

**Defaults of this module:** reserves, cold outage, large load and the 3 GW storage target are **off**, so the default
run is the plain base model with the limit. Switch them on as needed.

## Run

```bash
python -m model.modelingoption.stochastic_reliability                                   # each scenario <= 50 % of the no-limit run, no target
python -m model.modelingoption.stochastic_reliability --by expected
python -m model.modelingoption.stochastic_reliability --by zone --kind percent --value 0.002
python -m model.modelingoption.stochastic_reliability --by scenario --kind mwh --value 1000
python -m model.modelingoption.stochastic_reliability --goal data                       # with the 3 GW target
python -m model.modelingoption.stochastic_reliability --reserves --outage --large-load 0.25 --flexible-price 1000
python -m model.modelingoption.stochastic_reliability --horizon 2030-01-26 7 --solver highs     # one-week test
python -m model.modelingoption.cases_reliability reliability    # no limit / by scenario / expected / by zone / with the target (5 cases)
python -m model.modelingoption.cases_reliability levels         # expected <= 75 / 50 / 25 / 10 % of the no-limit run (4 cases)
python -m model.modelingoption.cases_reliability zone           # each zone <= 0.002 / 0.001 / 0.0005 / 0.0001 % of its demand (4 cases)
python -m model.modelingoption.cases_reliability switches       # the limit with reserves, cold outage and 25 % large load (4 cases)
```

```python
from model.modelingoption.stochastic_reliability import RELIABILITY_DEFAULTS, run
Xs, sol, info, out_dir = run(dict(RELIABILITY_DEFAULTS))                                  # Cihang's experiment, full year
Xs, sol, info, out_dir = run(dict(RELIABILITY_DEFAULTS, reliability_by="zone", reliability_kind="percent", reliability_value=0.001))

from model.modelingoption.cases_reliability import run_cases_reliability, CASE_SETS_RELIABILITY
table, zones, out_dir = run_cases_reliability(CASE_SETS_RELIABILITY["levels"], name="levels")
```

A case with `kind="fraction"` solves two models, so it takes about twice as long. A limit that storage cannot meet makes
the model infeasible; the run then stops with the solver's message.

## Results

`results/STOREL_<...>_<time>/` holds the files of a `stochastic_outage` run plus:

| file | content |
|---|---|
| `summary.txt` | first the limits (cap, unserved energy, binding or not), the run without the limit, and the cost of the limit in $ per MWh avoided |
| `reliability_caps.csv` | the same table |
| `reference/` | solver log of the run without the limit (`kind="fraction"` only) |
| `run.json` | adds `reliability` |

Cost of the limit = (investment and operating cost added by the limit, load-shedding cost aside) / (MWh of unserved energy
avoided). Compare it with the value of lost load (10,000 $/MWh).

## Is there an official limit by zone?

No. The NYSRC criterion is a loss of load expectation of at most 0.1 event-days per year for the NYCA. The NYSRC reports
expected unserved energy for information and has no criterion for it; its 2026 IRM study draft notes that criteria based on
normalized EUE are typically below 0.002 %. Zones J and K have locational capacity requirements derived from the LOLE
criterion, not limits on unserved energy. The `percent` kind lets a normalized limit be set by zone.

In this model the zone where demand is left unserved is largely arbitrary (see the formulation document), so a zonal limit
as a fraction of the model's own zonal result is not recommended; use `percent` for zonal limits.

## Checks made

- **Same result as Cihang's package.** On his test (7 days from 2030-01-26, no target, HiGHS, operating cost not scaled to a
  year): reference objective 82,736,989.57 $, EUE 2,309.76 MWh; with the limit 899.7 MW / 2,373.87 MWh, objective
  167,520,195.89 $, EUE 1,154.88 MWh, caps S2 2,346.8 and S4 8,028.6 MWh. Both codes give these numbers.
- Note the one difference on short horizons: this module scales the operating cost of a partial horizon to a year
  (x 8760 / hours), like the other models of the repository; Cihang's package does not. On the full year they are the same.
- `python -m model.modelingoption.cases_reliability reliability --horizon 2030-01-28 2 --solver highs`: five cases run, files written.
- Not run here: any full-year case.
