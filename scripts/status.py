"""Status (Red / Amber / Green), grid-limited badge, and estimated equipment shortfall + spot revenue.

Rules (recent = last 3 months of the window, last = its last month; see period.py):
  New       : under 10 months of data, or no AEMO 'available output' (UIGF) series
  Red       : recent peer ratio < 0.80 and last month < 0.95, with equipment evidence
              (recent reported equipment availability < 85%) or recent ratio < 0.60
  Amber     : not Red, and recent ratio < 0.90, or any recent month < 0.60,
              or 12-month equipment availability < 85% (>= 90 days reported)
  Green     : otherwise
  Grid-limited badge: curtailment at non-negative prices >= 20% of available energy

Shortfall (rough estimate): each farm's 'good level' = 90th (solar) or 75th (wind, noisier) percentile of its monthly peer ratios, capped 1.1.
  expected month = peer median available CF x good level x capacity x hours.
  shortfall = max(sum of expected - sum of available energy, 0) over the recent 3 months, so month-to-month noise cancels.
  value = each month's gap x the farm's own output-weighted NSW spot price that month (negative prices as 0), summed, floored at 0.
"""
import period as P
import json
import duckdb
import numpy as np
import pandas as pd

a = pd.read_csv("annual2.csv")
m = pd.read_csv("monthly2.csv")
recent = P.RECENT

months_n = m.groupby("duid")["month"].nunique().rename("months")
rec = m[m.month.isin(recent)]
r = rec.groupby("duid").agg(ratio_recent=("ratio", "mean"), ratio_min_recent=("ratio", "min"),
                            eq_recent=("eq_avail", "mean")).reset_index()
last = m[m.month == P.LAST][["duid", "ratio", "eq_avail"]].rename(
    columns={"ratio": "ratio_last", "eq_avail": "eq_last"})
normal = m.groupby("duid")["ratio"].median().clip(upper=1.1).rename("normal").reset_index()
a = (a.drop(columns=["ratio_recent"], errors="ignore").merge(months_n.reset_index(), on="duid")
     .merge(r, on="duid", how="left").merge(last, on="duid", how="left").merge(normal, on="duid", how="left"))


def status(x):
    if x.months < 10 or not x.has_uigf:
        return "New / limited data"
    eq_ev = pd.notna(x.eq_recent) and x.eq_recent < 0.85
    if x.ratio_recent < 0.80 and x.ratio_last < 0.95 and (eq_ev or x.ratio_recent < 0.60):
        return "Red"
    if (x.ratio_recent < 0.90 or x.ratio_min_recent < 0.60
            or (pd.notna(x.eq_avail) and x.eq_avail < 0.85 and x.eq_days >= 90)):
        return "Amber"
    return "Green"


a["status"] = a.apply(status, axis=1)
a["grid_limited"] = a["curt_grid_pct"] >= 0.20

con = duckdb.connect()
# realised spot price per farm-month (output-weighted, negative prices floored at 0)
rp = con.execute("""
SELECT x.duid, STRFTIME(DATE_TRUNC('month', x.ts - INTERVAL 5 MINUTE), '%Y-%m') AS month,
       SUM(GREATEST(x.mw, 0) * GREATEST(p.RRP, 0)) / NULLIF(SUM(GREATEST(x.mw, 0)), 0) AS price
FROM 'pq/*.parquet' x LEFT JOIN 'price.parquet' p USING (ts) GROUP BY 1, 2
""").df()
q = m.groupby(["duid", "fuel"])["ratio"].quantile([0.75, 0.9]).unstack().reset_index()
q["good_level"] = q.apply(lambda r: r[0.75] if r["fuel"] == "Wind" else r[0.9], axis=1).clip(upper=1.1)
good = q[["duid", "good_level"]]
mm = m.merge(good, on="duid").merge(a[["duid", "cap"]], on="duid").merge(rp, on=["duid", "month"], how="left")
mm["hours"] = mm["n"] * 5 / 60
mm["expected_mwh"] = mm["peer_acf"] * mm["good_level"] * mm["cap"] * mm["hours"]
mm["short_mwh"] = (mm["expected_mwh"] - mm["avail_mwh"]).clip(lower=0)
mm["short_aud"] = mm["short_mwh"] * mm["price"]
mm.to_csv("monthly_final.csv", index=False)
w = mm[mm.month.isin(recent)].copy()
w["gap_mwh"] = w["expected_mwh"] - w["avail_mwh"]
w["gap_aud"] = w["gap_mwh"] * w["price"]
sf = w.groupby("duid")[["gap_mwh", "gap_aud"]].sum().clip(lower=0).reset_index().rename(
    columns={"gap_mwh": "short_mwh", "gap_aud": "short_aud"})
a = a.merge(sf, on="duid", how="left").merge(good, on="duid", how="left")

# curtailment revenue at positive prices (grid-limited farms), whole year
cr = con.execute("""
SELECT x.duid,
       SUM(GREATEST(l.uigf - GREATEST(x.mw, 0), 0) * GREATEST(p.RRP, 0)) * 5.0 / 60 AS curt_aud
FROM 'pq/*.parquet' x JOIN 'pq_load/*.parquet' l USING (ts, duid) LEFT JOIN 'price.parquet' p USING (ts)
GROUP BY 1
""").df()
a = a.merge(cr, on="duid", how="left")
a.to_csv("final.csv", index=False)

pd.set_option("display.width", 250)
cols = ["duid", "station", "fuel", "cap", "status", "grid_limited", "ratio", "ratio_recent", "ratio_last",
        "eq_avail", "eq_recent", "curt_grid_pct", "curt_econ_pct", "short_mwh", "short_aud", "curt_aud"]
print(a["status"].value_counts().to_string())
print(a[cols].sort_values(["status", "ratio_recent"]).round(3).to_string())
