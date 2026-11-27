"""
fetch_outage_weather.py -- download the hourly temperatures used by the cold-weather outage extension.

    python scripts/fetch_outage_weather.py

Source: Open-Meteo Historical Weather API (https://open-meteo.com), ERA5 reanalysis, temperature at 2 m in deg C,
local time (America/New_York). One point per NYISO load zone (table STATIONS). Data are CC BY 4.0.
Writes data_raw/weather/temperature_<event>.csv (timestamp + zones A-K). The files are kept in the repository, so this
script only needs to run again when the stations or the periods change. scripts/build_outage_v4.py reads the files.
"""
import json
import os
import urllib.parse
import urllib.request

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "data_raw", "weather")
# zone: (place, latitude, longitude). One representative point per zone: the main load centre.
STATIONS = {
    "A": ("Buffalo", 42.94, -78.73), "B": ("Rochester", 43.12, -77.67), "C": ("Syracuse", 43.11, -76.10),
    "D": ("Massena", 44.94, -74.85), "E": ("Utica", 43.15, -75.38), "F": ("Albany", 42.75, -73.80),
    "G": ("Poughkeepsie", 41.63, -73.88), "H": ("Millwood", 41.20, -73.80), "I": ("Yonkers", 40.93, -73.90),
    "J": ("New York City (Central Park)", 40.78, -73.97), "K": ("Islip", 40.79, -73.10),
}
# period: (first day, last day). A few days are added on both sides of the two events.
PERIODS = {"elliott_2022": ("2022-12-18", "2022-12-31"), "fern_2026": ("2026-01-18", "2026-02-17"),
           "baseline_2021": ("2021-01-01", "2021-12-31")}        # 2021 = weather year of the load, wind and solar shapes


def fetch(first, last):
    q = dict(latitude=",".join(str(v[1]) for v in STATIONS.values()), longitude=",".join(str(v[2]) for v in STATIONS.values()),
             start_date=first, end_date=last, hourly="temperature_2m", timezone="America/New_York", temperature_unit="celsius")
    url = "https://archive-api.open-meteo.com/v1/archive?" + urllib.parse.urlencode(q, safe=",")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "python-urllib"}), timeout=120) as r:
        data = json.load(r)
    assert len(data) == len(STATIONS)
    df = pd.DataFrame({z: d["hourly"]["temperature_2m"] for z, d in zip(STATIONS, data)})
    df.insert(0, "timestamp", pd.to_datetime(data[0]["hourly"]["time"]))
    return df


def main():
    os.makedirs(OUT, exist_ok=True)
    pd.DataFrame([dict(zone=z, place=p, latitude=la, longitude=lo) for z, (p, la, lo) in STATIONS.items()]).to_csv(
        os.path.join(OUT, "stations.csv"), index=False)
    for name, (first, last) in PERIODS.items():
        df = fetch(first, last)
        assert df.drop(columns="timestamp").notna().all().all(), f"{name}: missing temperatures"
        df.to_csv(os.path.join(OUT, f"temperature_{name}.csv"), index=False)
        print(name, len(df), "hours;", "coldest hour by zone:", df.drop(columns="timestamp").min().round(1).to_dict())


if __name__ == "__main__":
    main()
