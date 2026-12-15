"""Asset-management layer on top of the fleet results (ISO 55001 view).

Adds to farms.json, per farm, 12 months Nov 2025 - Oct 2026:
  Energy loss breakdown (MWh):
    expected    = actual + grid loss + price loss + below-typical gap
    below typical = max(sum over 12 months of (peer median available CF x capacity x hours) - available energy, 0):
                  what the farm could not make available compared with a typical NSW farm of its type
                  (equipment, design or site; ups and downs cancel over the year)
    grid        = curtailment while the NSW price was >= 0
    price       = curtailment while the NSW price was < 0
  Values (AUD): gap and grid loss priced at the farm's own realised NSW spot price (negative prices as 0).
  Risk (ISO 55001:2024 6.1): likelihood 1-5 from months below 80 vs peers in the last 6 months,
    consequence 1-5 from the Aug-Oct gap value x 4 (annual rate), taking the smaller of the gap to
    the farm's own good level and the gap to a typical farm, so a healthy farm is not penalised; score = L x C (High >= 15, Medium 8-14, Low < 8).
  Data confidence (ISO 55001:2024 7.6 Data and information): High = available-output series + >= 300 days of equipment reports,
    Medium = available-output series + >= 90 days, else Low.
Adds a weather check from weather_adjust.py (see comment below).
Also writes evidence.json (public reports that support or give context to a finding)
and actions.json (proposed actions for the Red farms; suggestions, not real site actions).
"""
import json
import math
import pathlib
import pandas as pd

HERE = pathlib.Path(__file__).parent
farms = json.load(open("out/farms.json"))
rows = farms["rows"]
a = pd.read_csv("final.csv").set_index("duid")
m = pd.read_csv("monthly_final.csv")


def r(x, n=0):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), n)


last6 = ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]
for row in rows:
    d = row["duid"]
    x = a.loc[d]
    mm = m[m.duid == d]
    has = bool(x.has_uigf) and int(x.months) >= 10
    eq_days = 0 if pd.isna(x.eq_days) else int(x.eq_days)
    row["equip_report_days"] = eq_days
    if bool(x.has_uigf) and eq_days >= 300:
        conf = "High"
    elif bool(x.has_uigf) and eq_days >= 90:
        conf = "Medium"
    else:
        conf = "Low"
    row["data_confidence"] = conf
    if not has:
        for k in ["actual_mwh", "grid_loss_mwh", "price_loss_mwh", "below_typical_mwh", "expected_mwh",
                  "below_typical_aud", "grid_loss_aud", "risk_likelihood", "risk_consequence", "risk_score",
                  "lost_value_per_month_recent"]:
            row[k] = None
        row["risk_level"] = "Not rated"
        continue
    actual = mm.mwh.sum()
    price = mm.curt_econ_mwh.sum()
    grid = mm.curt_mwh.sum() - price
    typical = (mm.peer_acf * mm.cap * mm.hours).sum()
    equip = max(typical - mm.avail_mwh.sum(), 0)
    equip_aud = max(((mm.peer_acf * mm.cap * mm.hours - mm.avail_mwh) * mm.price).sum(), 0)
    row.update({
        "actual_mwh": r(actual), "grid_loss_mwh": r(grid), "price_loss_mwh": r(price),
        "below_typical_mwh": r(equip), "expected_mwh": r(actual + grid + price + equip),
        "below_typical_aud": r(equip_aud), "grid_loss_aud": r(x.curt_aud),
        "lost_value_per_month_recent": r(x.short_aud / 3 if not pd.isna(x.short_aud) else None),
    })
    below = int((mm[mm.month.isin(last6)].ratio < 0.8).sum())
    lik = 1 if below == 0 else 2 if below == 1 else 3 if below == 2 else 4 if below <= 4 else 5
    win = mm[mm.month.isin(["2026-08", "2026-09", "2026-10"])]
    typ_gap_aud = max(((win.peer_acf * win.cap * win.hours - win.avail_mwh) * win.price).sum(), 0)
    v = min(0 if pd.isna(x.short_aud) else x.short_aud, typ_gap_aud) * 4
    con = 1 if v < 250e3 else 2 if v < 500e3 else 3 if v < 1e6 else 4 if v < 2e6 else 5
    s = lik * con
    row.update({"risk_likelihood": lik, "risk_consequence": con, "risk_score": s,
                "risk_level": "High" if s >= 15 else "Medium" if s >= 8 else "Low"})

# Weather check (scripts/weather_adjust.py): scale each farm's weather-adjusted index so that the median
# rated farm of the same type = 100 over the same period (12 months, Aug-Oct, or the month). Verdict for Red and Amber farms, Aug-Oct:
# Confirmed < 85, Partly 85-95, Not confirmed >= 95 (weather, site or design explains the low peer score).
wf = pd.read_csv("weather_farm.csv").set_index("duid")
wm = pd.read_csv("weather_monthly.csv")
fuel = {row["duid"]: row["fuel"] for row in rows}
rated = [row["duid"] for row in rows if row["status"] != "New / limited data" and row["duid"] in wf.index]
wr = wf.loc[rated].assign(fuel=[fuel[d] for d in rated])
base = wr.groupby("fuel").wx_index_12m.median()
base_recent = wr.groupby("fuel").wx_index_recent.median()
wm["fuel"] = wm.duid.map(fuel)
base_month = wm[wm.duid.isin(rated)].groupby(["fuel", "month"]).wx_index.median()
loc = pd.read_csv("farm_locations.csv").set_index("duid")
for row in rows:
    d = row["duid"]
    row["location_source"] = loc.loc[d, "loc_source"] if d in loc.index else None
    if d in wf.index and not pd.isna(wf.loc[d, "wx_index_12m"]):
        b = base[row["fuel"]]
        row["wx_index_12m"] = r(wf.loc[d, "wx_index_12m"] / b * 100)
        row["wx_index_recent"] = r(wf.loc[d, "wx_index_recent"] / base_recent[row["fuel"]] * 100)
    else:
        row["wx_index_12m"] = row["wx_index_recent"] = None
    v = row["wx_index_recent"]
    row["weather_check"] = (None if row["status"] not in ("Red", "Amber") or v is None else
                            "Confirmed" if v < 85 else "Partly" if v < 95 else "Not confirmed")
monthly = json.load(open("out/monthly.json"))
wmi = {(x.duid, x.month): x.wx_index for x in wm.itertuples()}
for mr in monthly["rows"]:
    v = wmi.get((mr["duid"], mr["month"]))
    mr["wx_index"] = None if v is None or pd.isna(v) else r(v / base_month[(mr["fuel"], mr["month"])] * 100)
monthly["meta"] = [mt for mt in monthly["meta"] if mt.get("type") != "code"] + [
    {"label": p.name, "value": p.read_text(), "type": "code", "lang": "python"}
    for p in [HERE / "build_data.py", HERE / "weather.py", HERE / "weather_adjust.py", HERE / "extend.py"]]
json.dump(monthly, open("out/monthly.json", "w"))

code = [{"label": p.name, "value": p.read_text(), "type": "code", "lang": "python"}
        for p in [HERE / "extract.py", HERE / "extract2.py", HERE / "analyse2.py", HERE / "status.py",
                  HERE / "build_data.py", HERE / "locations.py", HERE / "weather.py", HERE / "weather_adjust.py",
                  HERE / "extend.py"]]
farms["meta"] = [mt for mt in farms["meta"] if mt.get("type") != "code" and mt.get("label") != "Weather"] + [
    {"label": "Weather", "value": "Hourly modelled sunshine (GHI) and 100 m wind speed at each farm from Open-Meteo's Historical Forecast API (open-meteo.com, CC BY 4.0). Farm locations: OpenElectricity station list, or the AEMO register town via Open-Meteo geocoding."}]
farms["meta"] = farms["meta"] + code
json.dump(farms, open("out/farms.json", "w"))

ev = [
    {"duid": "MANSLR1", "station": "Manildra Solar Farm", "supports": "Grid-limited",
     "finding": "Owner said curtailment cut Manildra's output by 40% during its sale.",
     "publisher": "RenewEconomy", "date": "2021-08-31", "strength": "Strong",
     "url": "https://reneweconomy.com.au/value-of-australias-solar-projects-are-being-dented-by-growing-curtailment-issues/"},
    {"duid": "MANSLR1", "station": "Manildra Solar Farm", "supports": "Grid-limited",
     "finding": "WattClarity's GSD2022 found Manildra lost 48% and Molong 53% of output in calendar 2022.",
     "publisher": "WattClarity", "date": "2023-01", "strength": "Strong",
     "url": "https://wattclarity.com.au/?p=23928"},
    {"duid": "MOLNGSF1", "station": "Molong Solar Farm", "supports": "Grid-limited",
     "finding": "Same WattClarity GSD2022 analysis: Molong lost 53% of output in 2022.",
     "publisher": "WattClarity", "date": "2023-01", "strength": "Strong",
     "url": "https://wattclarity.com.au/?p=23928"},
    {"duid": "FLYCRKWF", "station": "Flyers Creek Wind Farm", "supports": "Turbines unavailable",
     "finding": "Blade damage left more than half of the 38 turbines out of action indefinitely.",
     "publisher": "Mudgee Guardian", "date": "2025", "strength": "Good",
     "url": "https://www.mudgeeguardian.com.au/story/9067181/flyers-creek-wind-farm-turbines-halted-by-damage/"},
    {"duid": "BERYLSF1", "station": "Beryl Solar Farm", "supports": "Repeat inverter faults",
     "finding": "Inverter malfunctions at Beryl and Manildra in the December quarter 2020; Beryl uses Ingeteam inverters.",
     "publisher": "RenewEconomy", "date": "2021-02-02", "strength": "Medium (history)",
     "url": "https://reneweconomy.com.au/inverter-issues-hit-nsw-solar-farms-just-as-owner-seeks-buyer-offers/"},
    {"duid": "FINLYSF1", "station": "Finley Solar Farm", "supports": "Context only",
     "finding": "Earlier owner reported losses at Finley from equipment problems and grid congestion.",
     "publisher": "RenewEconomy", "date": "2020-08", "strength": "Context",
     "url": "https://reneweconomy.com.au/uk-infrastructure-investor-suffers-big-losses-from-two-australia-solar-farms-93453/"},
    {"duid": "STWF1", "station": "Silverton Wind Farm", "supports": "Context only",
     "finding": "Silverton and Broken Hill solar have been hit by grid constraints in western NSW.",
     "publisher": "RenewEconomy", "date": "n.d.", "strength": "Context",
     "url": "https://reneweconomy.com.au/australias-biggest-wind-farm-at-coopers-gap-to-undergo-major-repairs-16117/"},
]
json.dump({"rows": ev, "meta": [{"label": "How compiled", "value": "Public news and analyst reports found by web search on 15 Dec 2026 and read before listing. 'Context' rows describe the farm's history, not the Nov 2025 - Oct 2026 finding."}]},
          open("out/evidence.json", "w"))

acts = [
    {"id": "A1", "duid": "FINLYSF1", "station": "Finley Solar Farm", "action": "Get the inverter fault log and the repair plan; confirm the return-to-service date", "iso_clause": "10.2 Nonconformity and corrective action", "priority": "High", "owner": "Asset manager", "due_in_days": 14, "status": "Open"},
    {"id": "A2", "duid": "FINLYSF1", "station": "Finley Solar Farm", "action": "Compare repair cost with lost revenue (repair vs replace) and check warranty or insurance cover", "iso_clause": "4.5 Decision-making", "priority": "High", "owner": "Asset manager", "due_in_days": 21, "status": "Open"},
    {"id": "A3", "duid": "STWF1", "station": "Silverton Wind Farm", "action": "Review turbine-by-turbine downtime and the O&M availability guarantee", "iso_clause": "8.3 Externally provided services", "priority": "High", "owner": "Asset manager", "due_in_days": 14, "status": "Open"},
    {"id": "A4", "duid": "STWF1", "station": "Silverton Wind Farm", "action": "Find the cause of whole-site stops on 5-6 Sep and 24-26 Oct (site substation or grid)", "iso_clause": "10.2 Nonconformity and corrective action", "priority": "High", "owner": "Asset manager", "due_in_days": 14, "status": "Open"},
    {"id": "A5", "duid": "BERYLSF1", "station": "Beryl Solar Farm", "action": "Root cause analysis of the September fault; check if it repeats the Nov 2025 fault and prevent a third", "iso_clause": "10.3 Predictive action", "priority": "Medium", "owner": "Asset manager", "due_in_days": 21, "status": "Open"},
    {"id": "A6", "duid": "MANSLR1", "station": "Manildra Solar Farm", "action": "List binding network constraints; assess a battery to store curtailed energy", "iso_clause": "6.2 Objectives and planning", "priority": "Medium", "owner": "Commercial / asset manager", "due_in_days": 30, "status": "Open"},
    {"id": "A7", "duid": "WRSF1", "station": "White Rock Solar Farm", "action": "Check trip records and protection settings; ask the owner to report availability every day", "iso_clause": "7.6 Data and information", "priority": "Medium", "owner": "Asset manager", "due_in_days": 21, "status": "Open"},
]
json.dump({"rows": acts, "meta": [{"label": "How made", "value": "Proposed by the analysis for each Red farm, from the data findings. These are suggestions, not real actions at the sites."}]},
          open("out/actions.json", "w"))

df = pd.DataFrame(rows)
print(df[df.risk_level != "Not rated"].sort_values("risk_score", ascending=False)[
    ["station", "status", "risk_likelihood", "risk_consequence", "risk_score", "risk_level", "data_confidence",
     "below_typical_mwh", "grid_loss_mwh", "price_loss_mwh", "below_typical_aud", "lost_value_per_month_recent"]].head(15).to_string())
print(df.data_confidence.value_counts().to_string())
tot = df[df.expected_mwh.notna()]
print("fleet expected", tot.expected_mwh.sum(), "actual", tot.actual_mwh.sum(), "equip", tot.below_typical_mwh.sum(),
      "grid", tot.grid_loss_mwh.sum(), "price", tot.price_loss_mwh.sum())
