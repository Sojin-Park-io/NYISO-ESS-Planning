# Weather data for the cold-weather outage extension

Downloaded by `scripts/fetch_outage_weather.py`, read by `scripts/build_outage_v4.py`.

| file | what |
|---|---|
| `stations.csv` | the point that stands for each NYISO load zone (place, latitude, longitude) |
| `temperature_elliott_2022.csv` | hourly temperature, 2022-12-18 to 2022-12-31 (Winter Storm Elliott) |
| `temperature_fern_2026.csv` | hourly temperature, 2026-01-18 to 2026-02-17 (the January-February 2026 cold) |
| `temperature_baseline_2021.csv` | hourly temperature, all of 2021 (the weather year of the load, wind and solar shapes) |

Source: Open-Meteo Historical Weather API (https://open-meteo.com/en/docs/historical-weather-api), ERA5 reanalysis,
temperature at 2 m in deg C, local time (America/New_York). Downloaded 2026-11-27. Open-Meteo data are licensed CC BY 4.0.
These are reanalysis values at a grid point, not airport observations.
