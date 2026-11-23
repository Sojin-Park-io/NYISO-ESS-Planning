# data_raw (not tracked)

Put raw downloads here. They stay out of git (see `.gitignore`).

| file | where to get it | used by |
|---|---|---|
| `2026-Gold-Book-Public.pdf` | NYISO website, Planning > Reliability Planning > Load & Capacity Data | `scripts/parse_gb26*.py` |
| `ext/boyuan276_NYgrid-python` | `git clone https://github.com/boyuan276/NYgrid-python` | `scripts/build_data_v3.py --src` |
| `ext/AndersonEnergyLab-Cornell_NYgrid` | `git clone https://github.com/AndersonEnergyLab-Cornell/NYgrid` | `scripts/build_data_v3.py --src` |
| EIA-930 hourly NYIS load (Jan 2026) | EIA Hourly Electric Grid Monitor | planned: cold-snap demand shape |
| NOAA hourly temperature by zone | NOAA ISD / LCD | planned: temperature-dependent outages |
