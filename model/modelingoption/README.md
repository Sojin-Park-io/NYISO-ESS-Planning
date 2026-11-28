# model/modelingoption/ — one modeling option per file

Each option adds constraints or data to the base model of `model/basic/` without changing it, and each builds on the one
before, so the last one (`stochastic_reliability.py`) contains all of them as switches. `model/final.py` uses that.

| option | model | inputs | case sets | data | formulation | notes |
|---|---|---|---|---|---|---|
| Operating reserves (NYISO 30-minute, five areas, ORDC prices) | `stochastic_reserve.py` | `reserve_inputs.py` | `cases_reserve.py` | `data_v4/Reserve_v4.xlsx` | `docs/nyiso_storage_planning_reserve.pdf` | `README_reserve.md` |
| Large loads (interconnection requests, flexible share) | `stochastic_largeload.py` | `largeload_inputs.py` | `cases_largeload.py` | `data_v4/LargeLoad_v4.xlsx` | `docs/nyiso_storage_planning_largeload.pdf` | `README_largeload.md` |
| Cold-weather generator outages | `stochastic_outage.py` | `outage_inputs.py` | `cases_outage.py` | `data_v4/Outage_v4.xlsx` | `docs/nyiso_storage_planning_outage.pdf` | `README_outage.md` |
| Limit on unserved energy | `stochastic_reliability.py` | – | `cases_reliability.py` | – | `docs/nyiso_storage_planning_reliability.pdf` | `README_reliability.md` |
| Storage cost ratio | (scales two inputs) | – | `cases_esscost.py` | – | – | docstring of the file |

Run one of them on its own, for example:

```bash
python -m model.modelingoption.stochastic_reserve --horizon 2030-01-27 7 --solver highs
python -m model.modelingoption.cases_outage outage
```

For normal use, run `model/final.py` and set the options there (see `model/OPTIONS.md`).
