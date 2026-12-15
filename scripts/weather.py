"""Hourly modelled weather at each farm over the window in period.py, from Open-Meteo's Historical Forecast API
(https://open-meteo.com, data CC BY 4.0). Variables: shortwave_radiation (W/m2, mean of the past hour)
and wind_speed_100m (m/s). Times are in Australia/Brisbane (UTC+10), the same clock as the NEM.
Writes weather.parquet: duid, ts (hour ending), ghi, wind100.
"""
import period as P
import json
import sys
import time
import urllib.request
import duckdb
import pandas as pd

START, END = (sys.argv[1], sys.argv[2]) if len(sys.argv) > 2 else (P.START_DATE, P.END_DATE)
API = "https://historical-forecast-api.open-meteo.com/v1/forecast"
loc = pd.read_csv("farm_locations.csv").dropna(subset=["lat"])
loc["key"] = loc.lat.round(3).astype(str) + "," + loc.lon.round(3).astype(str)
uniq = loc.drop_duplicates("key").reset_index(drop=True)

frames = []
for i in range(0, len(uniq), 10):
    chunk = uniq.iloc[i:i + 10]
    url = (f"{API}?latitude={','.join(chunk.lat.round(4).astype(str))}&longitude={','.join(chunk.lon.round(4).astype(str))}"
           f"&start_date={START}&end_date={END}&hourly=shortwave_radiation,wind_speed_100m"
           f"&wind_speed_unit=ms&timezone=Australia%2FBrisbane")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=180) as r:
                data = json.loads(r.read().decode())
            break
        except Exception as e:  # rate limit or timeout: wait and retry
            print("retry", i, e)
            time.sleep(20 * (attempt + 1))
    else:
        raise SystemExit("weather download failed")
    data = data if isinstance(data, list) else [data]
    for key, d in zip(chunk.key, data):
        h = d["hourly"]
        frames.append(pd.DataFrame({"key": key, "ts": pd.to_datetime(h["time"]) + pd.Timedelta(hours=1),
                                    "ghi": h["shortwave_radiation"], "wind100": h["wind_speed_100m"]}))
    time.sleep(2)

w = pd.concat(frames).merge(loc[["duid", "key"]], on="key")[["duid", "ts", "ghi", "wind100"]]
duckdb.sql("COPY (SELECT * FROM w) TO 'weather.parquet' (FORMAT PARQUET)")
print(len(w), "rows,", w.duid.nunique(), "farms,", w.ts.min(), "to", w.ts.max(), "| missing ghi", w.ghi.isna().mean().round(4))
