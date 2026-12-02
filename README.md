<div align="center">

# 🔋 NYISO Energy Storage Planning for Extreme Cold

### Where, and how much, storage should New York build by 2030 to get through a severe winter?

**Siting and sizing of energy storage in the 11 NYISO load zones with a two-stage stochastic model**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Model](https://img.shields.io/badge/Model-two--stage%20stochastic%20MILP-333F48)
![Solver](https://img.shields.io/badge/Solver-Gurobi%20%7C%20HiGHS-BF5700)
![System](https://img.shields.io/badge/System-NYISO%2C%2011%20zones%2C%202030-257DE0)
![Horizon](https://img.shields.io/badge/Horizon-8%2C760%20hours-00B894)

**Sojin Park · Cihang Huang**

Course project, **CE 397 (18095): Energy System Operation and Optimization**, Fall 2026<br>
The University of Texas at Austin · Instructor: Dr. Javad Mohammadi

[📑 Slides](slides/NYISO_ESS_Planning_Slides.pdf) ·
[📐 Formulation](docs/nyiso_storage_planning.pdf) ·
[⚙️ Model options](model/OPTIONS.md) ·
[🗂️ Data sources](data_raw/SOURCES.md)

</div>

---

## 🎯 Goal

New York State's energy storage goal is **6 GW by 2030**, of which **3,000 MW is new bulk storage**. This project asks a
planning question behind that 3 GW:

> **In which NYISO zones, and with how much power and energy, should storage be installed so that the 2030 system
> gets through an extreme cold event at the lowest cost?**

We build a 2030 data set of the New York grid from public sources and solve a storage siting and sizing model over a
full year, under four winter-weather scenarios.

<div align="center">
<img src="docs/figures/siting_by_future.png" width="880" alt="New storage by zone in four futures">
</div>

> 📑 **Results.** The findings, with all figures, are in the slides:
> [`slides/NYISO_ESS_Planning_Slides.pdf`](slides/NYISO_ESS_Planning_Slides.pdf).

---

## 🧮 Model

**Two-stage stochastic mixed-integer program**, 11 zones, 14 transmission links, 8,760 hours.

| Stage | Decision |
|---|---|
| **1. Invest** (before the weather is known) | build storage in a zone or not, its power (MW) and energy (MWh), 2 to 10 hours |
| **2. Operate** (in each of the four scenarios) | generation, renewable curtailment, flows between zones, charging and discharging, reserves, unserved load |

**Objective**: annual storage cost + expected operating cost (fuel, unserved energy at 10,000 $/MWh, reserve shortage
at the NYISO demand curves).

Every extension is a switch in [`model/final.py`](model/final.py):

| Switch | What it adds |
|---|---|
| 🎯 `goal_statewide_mw` | the 3,000 MW storage target, or no target |
| 🛟 `reserves` | NYISO 30-minute reserve requirements in five regions |
| 🧊 `cold_outage` | generator outages that rise as the temperature falls |
| 🏭 `large_load_share` | data centres and other large loads from the interconnection queue (up to 9,708 MW) |
| 🌬️ `re_sheet` | firm renewable projects, or the build needed for the CLCPA 70 % target |
| 📉 `reliability_by` | a limit on expected unserved energy instead of a MW target |
| 💲 `ess_cost_scale` | storage cost sensitivity |

Formulation: [`docs/`](docs) (base model and one document per extension).

---

## 📁 Repository

| Path | Content |
|---|---|
| 📌 [`model/final.py`](model/final.py) | **the final model**: all options, case sets, results and figures |
| 📖 [`model/OPTIONS.md`](model/OPTIONS.md) | every option and how to write a case |
| 🧱 [`model/basic/`](model/basic) | base model: deterministic and two-stage stochastic |
| 🧩 [`model/modelingoption/`](model/modelingoption) | one extension per file: reserves, large loads, cold outages, reliability limit, storage cost |
| 🖼️ [`model/plot_results.py`](model/plot_results.py) | maps and charts of a run ([guide](model/README_plots.md)) |
| 🗃️ [`data_v4/`](data_v4) | **the model inputs** (generators, demand, renewables, network, storage, reserves, large loads, outages) |
| 🗂️ [`data_raw/`](data_raw) | original sources and intermediate data ([source register](data_raw/SOURCES.md)) |
| 🛠️ [`scripts/`](scripts) | builds the data set from the sources |
| 📐 [`docs/`](docs) | mathematical formulation (PDF and LaTeX) and the figure of this page |
| 📑 [`slides/`](slides) | presentation and its figures |

<details>
<summary><b>Rebuilding the data set from the sources</b></summary>

The NYISO documents are not redistributed here. Download the 2026 Gold Book from
[nyiso.com](https://www.nyiso.com/load-capacity-data-report-gold-book-) and save it as
`data_raw/nyiso/2026-Gold-Book-Public.pdf` first (other sources: [`data_raw/SOURCES.md`](data_raw/SOURCES.md)).
The model itself runs from `data_v4/` without this step.

```bash
pdftotext -layout data_raw/nyiso/2026-Gold-Book-Public.pdf data_raw/local/gb26.txt
python scripts/parse_gb26.py      data_raw/local/gb26.txt data_raw/data_gb26_parsed/gb26_units.csv
python scripts/parse_gb26_iv1a.py data_raw/local/gb26.txt data_raw/data_gb26_parsed/gb26_iv1a.csv
python scripts/parse_gb26_iv7.py  data_raw/local/gb26.txt data_raw/data_gb26_parsed/gb26_iv7.csv
python scripts/parse_gb26_iii3.py data_raw/local/gb26.txt data_raw/data_gb26_parsed
python scripts/build_data_v3.py          # sources -> data_raw/data_v3
python scripts/aggregate_generators.py   # representative generators
python scripts/build_data_v4.py          # data_raw/data_v3 -> data_v4 (model inputs)
python scripts/build_reserve_v4.py       # data_v4/Reserve_v4.xlsx
python scripts/build_largeload_v4.py     # data_v4/LargeLoad_v4.xlsx
python scripts/build_outage_v4.py        # data_v4/Outage_v4.xlsx
```

</details>

---

## 🗂️ Data

The 2030 data set is built from public sources. The main ones:

| Source | Used for |
|---|---|
| NYISO 2026 Load & Capacity Data Report (Gold Book) | generators, demand forecast, storage and large-load queue |
| NYISO Locational Reserve Requirements, Market Services Tariff 15.4 | reserve requirements and shortage prices |
| NYISO / NYSRC winter fuel availability constraints (2026) | winter fuel limit |
| NYISO real-time load of Winter Storm Elliott (2022) and the 2026 cold stretch | winter scenarios |
| NREL Annual Technology Baseline 2025 | storage cost |
| Ahmadi et al. (2025), *Applied Energy* 401:126706 | renewable capacities for the CLCPA case |
| NYgrid-python (Cornell, MIT licence) | heat rates, network parameters, hourly shapes |

Copyrighted source documents are linked, not stored. Every column of every input file is traced in [`data_v4/DataSources_v4.xlsx`](data_v4/DataSources_v4.xlsx) and
[`data_raw/SOURCES.md`](data_raw/SOURCES.md).

---

## 👥 Authors

| | |
|---|---|
| **Sojin Park** | PhD student, Electrical and Computer Engineering |
| **Cihang Huang** | PhD student, Civil Engineering |

CE 397 (18095): Energy System Operation and Optimization, Fall 2026, The University of Texas at Austin<br>
Instructor: **Dr. Javad Mohammadi**

This is a course project. The results depend on the assumptions listed in the slides and the formulation and are not
a planning recommendation.
