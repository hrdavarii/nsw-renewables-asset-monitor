"""Asset-manager view of NSW solar and wind farms over the 12-month window in period.py.

Energy chain per farm:
  available energy (UIGF: what the farm could make, given weather and its own equipment)
  - curtailment (UIGF above actual output; split by NSW price: negative = economic, else grid/constraint)
  = actual energy

Equipment KPIs:
  - Equipment availability: share of inverters/turbines reported available (INTERMITTENT_CLUSTER_AVAIL).
  - Outage hours: runs where available output is < 2% of capacity while the same-fuel fleet
    median is > 30% (solar only 10:00-15:00 NEM time), at least 1 h (solar) or 3 h (wind).
  - Peer ratio: available capacity factor / median of same-fuel farms (site, design and equipment together).
"""
import period as P
import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
units = pd.read_csv("re_units.csv").rename(columns={
    "DUID": "duid", "STATIONNAME": "station", "MAXCAPACITY": "cap",
    "REGISTEREDCAPACITY": "regcap", "PARTICIPANTID": "participant", "CITY": "town"})
units["fuel"] = units["CO2E_ENERGY_SOURCE"].str.strip()
units = units[["duid", "station", "fuel", "cap", "regcap", "participant", "town"]]
con.register("units", units)

con.execute("""
CREATE TABLE s AS
SELECT x.ts, x.duid, u.fuel, u.cap, GREATEST(x.mw, 0) AS mw,
       l.uigf, l.capflag, p.RRP AS rrp
FROM 'pq/*.parquet' x
JOIN units u USING (duid)
LEFT JOIN 'pq_load/*.parquet' l USING (ts, duid)
LEFT JOIN 'price.parquet' p USING (ts)
WHERE u.cap > 5
""")
n_int = con.execute("SELECT COUNT(*) FROM 'price.parquet'").fetchall()[0][0]

con.execute(f"""
CREATE TABLE cover AS
SELECT duid, COUNT(*) AS n, COUNT(uigf) AS n_uigf, MIN(ts) AS first_ts,
       COUNT(*) >= 0.95 * {n_int} AS full_year,
       COUNT(uigf) >= 0.95 * {n_int} AS has_uigf
FROM s GROUP BY duid
""")

# reference: median available output (or actual where no UIGF) of full-year farms, same fuel, same interval
con.execute("""
CREATE TABLE fleet AS
SELECT s.ts, s.fuel, MEDIAN(LEAST(COALESCE(s.uigf, s.mw) / s.cap, 1.1)) AS fmed
FROM s JOIN cover c USING (duid) WHERE c.full_year AND c.has_uigf GROUP BY 1, 2
""")

con.execute("""
CREATE TABLE j AS
SELECT s.*, f.fmed,
       LEAST(COALESCE(s.uigf, s.mw) / s.cap, 1.1) AS anorm,
       GREATEST(COALESCE(s.uigf, s.mw) - s.mw, 0) AS curt_mw,
       (LEAST(COALESCE(s.uigf, s.mw) / s.cap, 1.1) < 0.02 AND f.fmed > 0.30
        AND (s.fuel = 'Wind' OR HOUR(s.ts - INTERVAL 5 MINUTE) BETWEEN 10 AND 14)) AS dark
FROM s JOIN fleet f USING (ts, fuel)
""")

con.execute("""
CREATE TABLE runs AS
WITH t AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY duid ORDER BY ts)
          - ROW_NUMBER() OVER (PARTITION BY duid, dark ORDER BY ts) AS grp
  FROM j
)
SELECT duid, fuel, grp, MIN(ts) - INTERVAL 5 MINUTE AS start_ts, MAX(ts) AS end_ts, COUNT(*) AS n,
       COUNT(*) * 5.0 / 60 AS hours,
       SUM((fmed - anorm) * cap * 5.0 / 60) AS lost_mwh
FROM t WHERE dark GROUP BY duid, fuel, grp
HAVING COUNT(*) >= CASE WHEN fuel = 'Wind' THEN 36 ELSE 12 END
""")

# equipment availability from cluster data (latest offer already kept), per day
con.execute("""
CREATE TABLE eq AS
SELECT duid, DATE_TRUNC('month', day) AS month,
       SUM(avail) / NULLIF(SUM(avail + unavail), 0) AS eq_avail
FROM 'pq_cl/*.parquet' WHERE avail IS NOT NULL AND unavail IS NOT NULL GROUP BY 1, 2
""")

monthly = con.execute("""
SELECT duid, fuel, DATE_TRUNC('month', ts - INTERVAL 5 MINUTE) AS month,
       SUM(mw) * 5.0 / 60 AS mwh, SUM(COALESCE(uigf, mw)) * 5.0 / 60 AS avail_mwh,
       SUM(curt_mw) * 5.0 / 60 AS curt_mwh,
       SUM(CASE WHEN rrp < 0 THEN curt_mw ELSE 0 END) * 5.0 / 60 AS curt_econ_mwh,
       AVG(mw / cap) AS cf, AVG(anorm) AS acf, COUNT(*) AS n
FROM j GROUP BY 1, 2, 3
""").df()
eqm = con.execute("SELECT * FROM eq").df()
monthly = monthly.merge(eqm, on=["duid", "month"], how="left")
monthly["month"] = pd.to_datetime(monthly["month"]).dt.strftime("%Y-%m")
cover = con.execute("SELECT * FROM cover").df()
ref_ids = set(cover.loc[cover.full_year & cover.has_uigf, "duid"])
peer = (monthly[monthly.duid.isin(ref_ids)].groupby(["fuel", "month"])["acf"].median()
        .rename("peer_acf").reset_index())
monthly = monthly.merge(peer, on=["fuel", "month"], how="left")
monthly["ratio"] = monthly["acf"] / monthly["peer_acf"]

annual = con.execute("""
SELECT duid, fuel, SUM(mw) * 5.0 / 60 AS mwh, SUM(COALESCE(uigf, mw)) * 5.0 / 60 AS avail_mwh,
       SUM(curt_mw) * 5.0 / 60 AS curt_mwh,
       SUM(CASE WHEN rrp < 0 THEN curt_mw ELSE 0 END) * 5.0 / 60 AS curt_econ_mwh,
       AVG(mw / cap) AS cf, AVG(anorm) AS acf
FROM j GROUP BY 1, 2
""").df()
runs = con.execute("SELECT * FROM runs").df()
ra = runs.groupby("duid").agg(out_hours=("hours", "sum"), out_events=("hours", "size"),
                              out_lost_mwh=("lost_mwh", "sum"), longest_h=("hours", "max")).reset_index()
eqa = con.execute("""
SELECT duid, SUM(avail) / NULLIF(SUM(avail + unavail), 0) AS eq_avail, COUNT(DISTINCT day) AS eq_days
FROM 'pq_cl/*.parquet' WHERE avail IS NOT NULL AND unavail IS NOT NULL GROUP BY 1
""").df()
annual = (annual.merge(ra, on="duid", how="left").merge(eqa, on="duid", how="left")
          .merge(units, on=["duid", "fuel"]).merge(cover, on="duid"))
for c in ["out_hours", "out_events", "out_lost_mwh", "longest_h"]:
    annual[c] = annual[c].fillna(0)
peer_y = annual[annual.duid.isin(ref_ids)].groupby("fuel")["acf"].median().rename("peer_acf_y")
annual = annual.merge(peer_y, on="fuel")
annual["ratio"] = annual["acf"] / annual["peer_acf_y"]
annual["curt_pct"] = annual["curt_mwh"] / annual["avail_mwh"]
annual["curt_econ_pct"] = annual["curt_econ_mwh"] / annual["avail_mwh"]
annual["curt_grid_pct"] = annual["curt_pct"] - annual["curt_econ_pct"]

recent = P.RECENT
r = (monthly.assign(recent=monthly.month.isin(recent)).groupby(["duid", "recent"])["ratio"].mean()
     .unstack())
r.columns = ["ratio_early", "ratio_recent"]
annual = annual.merge(r.reset_index(), on="duid", how="left")
annual["trend"] = annual["ratio_recent"] - annual["ratio_early"]

annual.to_csv("annual2.csv", index=False)
monthly.to_csv("monthly2.csv", index=False)
runs.to_csv("outages2.csv", index=False)
pd.set_option("display.width", 260)
cols = ["duid", "station", "fuel", "cap", "full_year", "has_uigf", "cf", "acf", "ratio", "curt_pct",
        "curt_econ_pct", "eq_avail", "eq_days", "out_hours", "out_events", "longest_h", "trend"]
print(n_int, len(ref_ids), "reference farms")
print(annual[cols].sort_values(["fuel", "ratio"]).round(3).to_string())
