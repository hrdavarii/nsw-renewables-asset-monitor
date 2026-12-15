"""Build a list of NSW solar and wind generating units from AEMO registration tables."""
import period as P
import io
import sys
import zipfile
import pandas as pd

RAW = sys.argv[1]
OUT = sys.argv[2]


def load(name):
    with zipfile.ZipFile(f"{RAW}/{name}_{P.YYYYMM}.zip") as z:
        text = z.read(z.namelist()[0]).decode("utf-8", "replace")
    lines = text.splitlines()
    header = next(l for l in lines if l.startswith("I,"))
    rows = [l for l in lines if l.startswith("D,")]
    df = pd.read_csv(io.StringIO("\n".join([header] + rows)), dtype=str)
    return df.iloc[:, 4:]


dus = load("DUDETAILSUMMARY")
dus["END_DATE"] = pd.to_datetime(dus["END_DATE"])
dus["START_DATE"] = pd.to_datetime(dus["START_DATE"])
cur = dus[dus["END_DATE"] > P.LAST + "-01"].sort_values("START_DATE").groupby("DUID").tail(1)
cur = cur[(cur["REGIONID"] == "NSW1") & (cur["DISPATCHTYPE"] == "GENERATOR")]

dud = load("DUDETAIL")
dud["EFFECTIVEDATE"] = pd.to_datetime(dud["EFFECTIVEDATE"])
dud["VERSIONNO"] = dud["VERSIONNO"].astype(int)
dud = dud.sort_values(["EFFECTIVEDATE", "VERSIONNO"]).groupby("DUID").tail(1)
dud = dud[["DUID", "REGISTEREDCAPACITY", "MAXCAPACITY", "INTERMITTENTFLAG"]]

dua = load("DUALLOC")
dua["EFFECTIVEDATE"] = pd.to_datetime(dua["EFFECTIVEDATE"])
dua = dua.sort_values("EFFECTIVEDATE").groupby(["DUID", "GENSETID"]).tail(1)

gu = load("GENUNITS")[["GENSETID", "CO2E_ENERGY_SOURCE", "REGISTEREDCAPACITY"]].rename(
    columns={"REGISTEREDCAPACITY": "GENSET_CAP"})
fuel = dua.merge(gu, on="GENSETID", how="left")
fuel = fuel.groupby("DUID")["CO2E_ENERGY_SOURCE"].agg(lambda s: ";".join(sorted(set(s.dropna())))).reset_index()

st = load("STATION")[["STATIONID", "STATIONNAME", "CITY"]]

m = cur[["DUID", "STATIONID", "PARTICIPANTID", "START_DATE"]].merge(dud, on="DUID", how="left")
m = m.merge(fuel, on="DUID", how="left").merge(st, on="STATIONID", how="left")
m.to_csv(OUT, index=False)
print(m["CO2E_ENERGY_SOURCE"].value_counts().to_string())
