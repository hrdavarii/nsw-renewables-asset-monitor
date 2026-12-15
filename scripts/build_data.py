"""Package results for the dashboard: farms.json and monthly.json, each {rows, meta} with the pipeline code."""
import period as P
import json
import math
import pathlib
import pandas as pd

HERE = pathlib.Path(__file__).parent
a = pd.read_csv("final.csv")
m = pd.read_csv("monthly_final.csv")
o = pd.read_csv("outages2.csv", parse_dates=["start_ts", "end_ts"])

# Readable names. AEMO's register has a typo ('Finely'), capitals, and one solar unit named after its wind farm.
fix = {"Finely Solar Farm": "Finley Solar Farm", "NEVERTIRE SOLAR FARM": "Nevertire Solar Farm",
       "MOREE SOLAR FARM": "Moree Solar Farm"}
a["station"] = a["station"].replace(fix)
a.loc[a.duid == "GULLRSF1", "station"] = "Gullen Range Solar Farm"
for d, n in {"NEWENSF1": "New England Solar Farm 1", "NEWENSF2": "New England Solar Farm 2",
             "GULLRWF1": "Gullen Range Wind Farm 1", "GULLRWF2": "Gullen Range Wind Farm 2"}.items():
    a.loc[a.duid == d, "station"] = n

rec = o[o.start_ts >= P.RECENT_START]
ro = rec.groupby("duid").agg(out_hours_recent=("hours", "sum"), out_events_recent=("hours", "size")).reset_index()
lg = rec.sort_values(["hours", "start_ts"], ascending=[False, True]).groupby("duid").head(1)[["duid", "hours", "start_ts"]].rename(
    columns={"hours": "longest_recent_h", "start_ts": "longest_recent_start"})
a = a.merge(ro, on="duid", how="left").merge(lg, on="duid", how="left")


def r(x, n=1):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), n)


rows = []
for x in a.sort_values(["station"]).itertuples():
    rows.append({
        "duid": x.duid, "station": x.station, "fuel": x.fuel, "status": x.status,
        "grid_limited": "Yes" if x.grid_limited else "No", "cap_mw": r(x.cap, 0), "owner_id": x.participant,
        "peer_index_12m": r(x.ratio * 100, 0), "peer_index_recent": r(x.ratio_recent * 100, 0),
        "cf_pct": r(x.cf * 100), "avail_cf_pct": r(x.acf * 100),
        "equip_avail_pct": r(x.eq_avail * 100), "equip_avail_recent_pct": r(x.eq_recent * 100),
        "grid_curtail_pct": r(x.curt_grid_pct * 100), "price_curtail_pct": r(x.curt_econ_pct * 100),
        "curtail_value_aud": r(x.curt_aud, 0),
        "shortfall_mwh": r(x.short_mwh, 0), "shortfall_aud": r(x.short_aud, 0),
        "outage_hours_12m": r(x.out_hours, 0), "outage_hours_recent": r(x.out_hours_recent if x.out_hours_recent == x.out_hours_recent else 0, 0),
        "outage_events_recent": int(x.out_events_recent) if x.out_events_recent == x.out_events_recent else 0,
        "longest_recent_h": r(x.longest_recent_h),
        "longest_recent_start": x.longest_recent_start.strftime("%Y-%m-%d %H:%M") if isinstance(x.longest_recent_start, pd.Timestamp) else None,
        "months_of_data": int(x.months),
    })

names = a.set_index("duid")["station"]
mrows = []
for x in m.sort_values(["duid", "month"]).itertuples():
    mrows.append({"duid": x.duid, "station": names.get(x.duid, x.duid), "fuel": x.fuel, "month": x.month,
                  "peer_index": r(x.ratio * 100, 0), "equip_avail_pct": r(x.eq_avail * 100),
                  "curtail_pct": r(x.curt_mwh / x.avail_mwh * 100 if x.avail_mwh else None),
                  "cf_pct": r(x.cf * 100), "peer_avail_cf_pct": r(x.peer_acf * 100)})

code = [{"label": p.name, "value": p.read_text(), "type": "code", "lang": "python"}
        for p in [HERE / "extract.py", HERE / "extract2.py", HERE / "analyse2.py", HERE / "status.py", HERE / "build_data.py"]]
inputs = [{"label": "Input", "value": "AEMO MMSDM monthly archive, " + P.WINDOW_LABEL + " (nemweb.com.au): "
           "DISPATCH_UNIT_SCADA, DISPATCHLOAD, INTERMITTENT_CLUSTER_AVAIL, DISPATCHPRICE, DUDETAIL, DUDETAILSUMMARY, DUALLOC, GENUNITS, STATION"},
          {"label": "Units", "value": "NSW1 region generators whose energy source is Solar or Wind, capacity above 5 MW; capacity = MAXCAPACITY"}]
pathlib.Path("out").mkdir(exist_ok=True)
json.dump({"rows": rows, "meta": inputs + code}, open("out/farms.json", "w"))
json.dump({"rows": mrows, "meta": inputs + code[-1:]}, open("out/monthly.json", "w"))
print(len(rows), len(mrows))
print(pd.DataFrame(rows).query("status in ['Red','Amber']")[["station", "status", "peer_index_recent", "equip_avail_recent_pct",
      "shortfall_mwh", "shortfall_aud", "outage_hours_recent", "outage_events_recent", "longest_recent_h", "longest_recent_start"]].to_string())
