"""Filter one month of AEMO DISPATCH_UNIT_SCADA to the chosen units and save as parquet."""
import subprocess
import sys
import duckdb
import pandas as pd

zip_path, units_csv, out_path = sys.argv[1:4]
units = pd.read_csv(units_csv)
duids = set(units["DUID"])

proc = subprocess.Popen(["unzip", "-p", zip_path], stdout=subprocess.PIPE, text=True, bufsize=1 << 20)
rows = []
for line in proc.stdout:
    if not line.startswith("D,"):
        continue
    p = line.split(",", 7)
    duid = p[5]
    if duid in duids:
        rows.append((p[4].strip('"'), duid, float(p[6])))
proc.wait()

df = pd.DataFrame(rows, columns=["ts", "duid", "mw"])
df["ts"] = pd.to_datetime(df["ts"], format="%Y/%m/%d %H:%M:%S")
duckdb.sql("COPY (SELECT * FROM df) TO '" + out_path + "' (FORMAT PARQUET)")
print(out_path, len(df), df["duid"].nunique())
