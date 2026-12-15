"""Weather-adjusted performance: each farm against its own weather-to-output curve.

For every farm, hourly available output (UIGF, or actual output where there is no UIGF series) as a share of
capacity is matched to the hour's modelled weather at the site: sunshine (GHI) for solar, 100 m wind speed for wind.
The farm's 'good' curve = 90th percentile of its output in each weather bin (solar 50 W/m2 bins above 20 W/m2,
wind 0.5 m/s bins), made non-decreasing. Expected output each hour = curve value at that hour's weather.
Weather-adjusted index for a period = 100 x available energy / expected energy.
Because the curve is the farm's own, weather, site and design (fixed vs tracking, turbine model) all cancel;
what is left is mostly equipment availability and derating. 100 = the farm's own good level.
Writes weather_monthly.csv and weather_farm.csv.
"""
import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
units = pd.read_csv("re_units.csv")[["DUID", "MAXCAPACITY", "CO2E_ENERGY_SOURCE"]]
units.columns = ["duid", "cap", "fuel"]
units["fuel"] = units.fuel.str.strip()
con.register("u", units)
h = con.execute("""
SELECT x.duid, DATE_TRUNC('hour', x.ts - INTERVAL 5 MINUTE) + INTERVAL 1 HOUR AS ts,
       AVG(LEAST(GREATEST(COALESCE(l.uigf, x.mw), 0) / u.cap, 1.1)) AS anorm, COUNT(*) AS n
FROM 'pq/*.parquet' x JOIN u USING (duid) LEFT JOIN 'pq_load/*.parquet' l USING (ts, duid)
WHERE u.cap > 5 GROUP BY 1, 2 HAVING COUNT(*) >= 10
""").df()
w = pd.read_parquet("weather.parquet")
h = h.merge(w, on=["duid", "ts"]).merge(units, on="duid")
h["month"] = (h.ts - pd.Timedelta(minutes=5)).dt.strftime("%Y-%m")

out = []
curves = {}
for duid, g in h.groupby("duid"):
    solar = g.fuel.iloc[0] == "Solar"
    x = g.ghi if solar else g.wind100
    step = 50.0 if solar else 0.5
    g = g.assign(bin=np.floor(x / step).astype(int))
    if solar:
        g = g[g.ghi > 20]
    stats = g.groupby("bin").anorm.agg(lambda s: s.quantile(0.9) if len(s) >= 10 else np.nan)
    stats = stats.reindex(range(int(stats.index.min()), int(stats.index.max()) + 1)).interpolate(limit_direction="both")
    curve = stats.cummax().clip(upper=1.05)
    curves[duid] = curve
    g = g.assign(expected=g.bin.map(curve))
    out.append(g[["duid", "month", "anorm", "expected"]])

e = pd.concat(out)
mon = e.groupby(["duid", "month"]).agg(avail=("anorm", "sum"), expected=("expected", "sum"), hours=("anorm", "size")).reset_index()
mon["wx_index"] = 100 * mon.avail / mon.expected
mon.to_csv("weather_monthly.csv", index=False)

recent = ["2026-08", "2026-09", "2026-10"]
f = mon.groupby("duid")[["avail", "expected"]].sum()
r = mon[mon.month.isin(recent)].groupby("duid")[["avail", "expected"]].sum()
farm = pd.DataFrame({"wx_index_12m": 100 * f.avail / f.expected, "wx_index_recent": 100 * r.avail / r.expected}).reset_index()
farm.to_csv("weather_farm.csv", index=False)

a = pd.read_csv("final.csv")[["duid", "station", "fuel", "status", "ratio_recent", "eq_recent"]]
cmp = a.merge(farm, on="duid", how="left")
cmp["peer_recent"] = cmp.ratio_recent * 100
pd.set_option("display.width", 200)
print(cmp[cmp.status.isin(["Red", "Amber"])].sort_values("wx_index_recent")[
    ["station", "fuel", "status", "peer_recent", "wx_index_recent", "wx_index_12m", "eq_recent"]].round(1).to_string())
print("\nGreen farms: wx_index_recent", cmp[cmp.status == "Green"].wx_index_recent.describe().round(1).to_dict())
