"""Farm locations for the weather step.

1. Exact station coordinates from OpenElectricity's public station list (MIT-licensed code repository):
   https://raw.githubusercontent.com/opennem/opennem/master/opennem/data/stations.json
2. Where a unit is not in that list, the town from AEMO's STATION register, looked up with
   Open-Meteo's geocoding service (New South Wales or ACT only). A few register towns are tiny
   localities, so a nearby town is used (ALIAS). Town level is close enough: the weather model grid is ~10-25 km.
Writes farm_locations.csv: duid, lat, lon, loc_source.
"""
import json
import time
import urllib.parse
import urllib.request
import pandas as pd

OE_URL = "https://raw.githubusercontent.com/opennem/opennem/master/opennem/data/stations.json"
GEO = "https://geocoding-api.open-meteo.com/v1/search?count=50&country=AU&name="
ALIAS = {"Tichular": "Wollar", "Bodangara": "Wellington", "Bodangora": "Wellington", "Montefiores": "Wellington",
         "Argyle": "Armidale", "Matheson": "Glen Innes", "Wuuluman": "Wellington", "Stubbo": "Gulgong"}


def get(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.loads(r.read().decode())


units = pd.read_csv("re_units.csv")
oe = {}
for st in get(OE_URL):
    loc = st.get("location") or {}
    for f in st.get("facilities", []):
        if loc.get("lat") is not None:
            oe[f["code"]] = (loc["lat"], loc["lng"])

rows = []
for u in units.itertuples():
    if u.DUID in oe:
        lat, lon = oe[u.DUID]
        rows.append((u.DUID, lat, lon, "OpenElectricity station list"))
        continue
    town = ALIAS.get(str(u.CITY).strip(), str(u.CITY).strip().title())
    res = get(GEO + urllib.parse.quote(town)).get("results", [])
    res = [r for r in res if r.get("admin1") in ("New South Wales", "Australian Capital Territory")]
    if res:
        rows.append((u.DUID, res[0]["latitude"], res[0]["longitude"], f"Town lookup: {town}"))
    else:
        rows.append((u.DUID, None, None, f"Not found: {town}"))
    time.sleep(0.3)

df = pd.DataFrame(rows, columns=["duid", "lat", "lon", "loc_source"])
df.to_csv("farm_locations.csv", index=False)
print(df.loc_source.str.split(":").str[0].value_counts().to_string())
print(df[~df.loc_source.str.startswith("OpenElectricity")].to_string())
