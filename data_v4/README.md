# data_v4: model inputs only

This folder holds only what enters the storage planning model (deterministic and two-stage stochastic).
Everything else (unit lists, intermediate steps, reference tables) stays in `data_raw/data_v3/`.
Where each sheet and column comes from is in **`DataSources_v4.xlsx`**.

`data_v4` is written by `python scripts/build_data_v4.py` from `data_raw/data_v3`. It copies values and changes none.
Do not edit these files by hand: change `data_raw/data_v3` (its build scripts) and run the script again.

| Workbook | Sheet | Rows | Content | Where it enters the model |
|---|---|---|---|---|
| `DemData_v4` | `Scenarios` | 4 | scenario S1-S4, label, probability, demand sheet | scenario set and weights (second stage) |
| | `Demand_S1` ... `Demand_S4` | 8760 each | hourly demand by zone A-K, MW | zonal balance; NYCA sum picks the fuel-limit tier |
| | `Parameters` | 1 | value of lost load, $/MWh | penalty on unserved demand |
| `REData_v4` | `RE_2030` | 8760 | hourly available wind + solar + hydro by zone, MW (base case) | free, curtailable supply; same in all scenarios. Shapes follow 2021 weather (land wind, hydro: NYISO; utility PV: ISO New England via EIA-930); offshore wind shape is synthetic |
| | `RE_2030_CLCPA` | 8760 | same at the capacities Ahmadi et al. (2025) assume for reaching the CLCPA targets in 2030; the renewable share is a model result, not set to exactly 70 % | sensitivity case (`re_sheet`) |
| `GenData_v4` | `Generators` | 63 | representative thermal / nuclear generators: zone, fuel class, winter and summer capability, cost, cost on oil | dispatch limits and generation cost |
| | `FuelLimit` | 5 | winter fuel tiers: NYCA load threshold, gas cap, gas + oil cap (zones F-K) | fuel availability constraint, Dec-Feb |
| `NetData_v4` | `Lines` | 14 | zone-to-zone links with forward / reverse limits, summer and winter | transport network |
| | `InterfaceGroups` | 4 | limits on sums of line flows | interface constraints |
| `ESSData_v4` | `Existing` | 9 | storage taken as given in 2030 by zone, MW and MWh: units in service plus two committed batteries in J (NYISO STRP-selected, 115 MW) | existing storage operation; batteries count toward goals |
| | `Goals` | 1 | minimum NEW storage power, statewide: 3,000 MW (bulk part of New York's 6 GW by 2030 goal) | policy constraint (first stage) |
| | `Parameters` | 6 | annualised cost of power and energy capacity, efficiencies, duration range | investment cost and storage operation |
| `DataSources_v4` | `Sources` | | one row per sheet / column: meaning, unit, use in the model, original source, how it was built, status | |
| | `Lines_detail` | | source of each line and interface limit | |

**All costs are in 2023 US dollars** (generation cost, storage cost, value of lost load). Fuel prices (2030 nominal), variable O&M
(2019 / 2021 dollars) and nuclear cost (2018 dollars) are converted with the CPI-U; the factors are in `data_raw/data_v3` GenData sheet `DollarYear`.

Seasons: winter capability and winter line limits apply in Nov-Apr, summer values in May-Oct. The fuel limit applies in Dec-Feb.

Not in the data but set in `model/basic/config.py` (assumptions): minimum size of a new site (50 MW), site fixed cost (0),
initial state of charge (50 %). New storage has no upper limit per zone (`x_max_by_zone` can set one for sensitivity runs).
The other projects of the interconnection queue are not inputs; they are listed in `data_raw/data_v3` ESSData `ESS_planned`
to compare the model siting with where developers propose storage.

Left out on purpose (not used by the model): CO2 rates, reserves, imports and external ties, unit-level generator data,
minimum output, ramp rates, no-load cost, large-load and SCR tables, the other renewable builds and cost cases.
