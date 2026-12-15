"""Filter one month of DISPATCHLOAD (UIGF, availability, cap flag) and
INTERMITTENT_CLUSTER_AVAIL (inverters/turbines available) to the chosen units."""
import subprocess
import sys
import duckdb
import pandas as pd

kind, zip_path, units_csv, out_path = sys.argv[1:5]
duids = set(pd.read_csv(units_csv)["DUID"])


def lines(path):
    p = subprocess.Popen(["unzip", "-p", path], stdout=subprocess.PIPE, text=True, bufsize=1 << 20)
    for line in p.stdout:
        if line.startswith("D,"):
            yield line
    p.wait()


if kind == "load":
    rows = []
    for line in lines(zip_path):
        p = line.split(",")
        if p[6] in duids and p[9] == "0":
            def f(x):
                return float(x) if x not in ("", "\n") else None
            rows.append((p[4].strip('"'), p[6], f(p[14]), f(p[36]), f(p[59]), f(p[62])))
    df = pd.DataFrame(rows, columns=["ts", "duid", "cleared", "avail", "capflag", "uigf"])
    df["ts"] = pd.to_datetime(df["ts"], format="%Y/%m/%d %H:%M:%S")
    df = df.drop_duplicates(["ts", "duid"])
else:
    best = {}
    for line in lines(zip_path):
        p = line.rstrip("\n").split(",")
        if p[5] not in duids:
            continue
        key = (p[4].strip('"'), p[5], p[7], int(p[8]))
        offer = p[6]
        if key not in best or offer > best[key][0]:
            un = float(p[9]) if p[9] else None
            av = float(p[10]) if len(p) > 10 and p[10] else None
            best[key] = (offer, un, av)
    rows = [(k[0], k[1], k[2], k[3], v[1], v[2]) for k, v in best.items()]
    df = pd.DataFrame(rows, columns=["day", "duid", "cluster", "period", "unavail", "avail"])
    df["day"] = pd.to_datetime(df["day"], format="%Y/%m/%d %H:%M:%S")

duckdb.sql("COPY (SELECT * FROM df) TO '" + out_path + "' (FORMAT PARQUET)")
print(out_path, len(df), df["duid"].nunique())
