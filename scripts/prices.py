"""Build the NSW 5-minute price series (price.parquet) from the monthly DISPATCHPRICE files in ./raw."""
import period as P
import glob
import io
import zipfile
import duckdb
import pandas as pd

frames = []
for f in sorted(f"raw/DISPATCHPRICE_{m.replace('-', '')}.zip" for m in P.MONTHS):
    with zipfile.ZipFile(f) as z:
        text = z.read(z.namelist()[0]).decode()
    lines = text.splitlines()
    header = next(l for l in lines if l.startswith("I,"))
    rows = [l for l in lines if l.startswith("D,")]
    df = pd.read_csv(io.StringIO("\n".join([header] + rows)), usecols=["SETTLEMENTDATE", "REGIONID", "INTERVENTION", "RRP"])
    frames.append(df[(df.REGIONID == "NSW1") & (df.INTERVENTION == 0)])
p = pd.concat(frames)
p["ts"] = pd.to_datetime(p.SETTLEMENTDATE, format="%Y/%m/%d %H:%M:%S")
p = p[["ts", "RRP"]].drop_duplicates("ts")
duckdb.sql("COPY (SELECT * FROM p) TO 'price.parquet' (FORMAT PARQUET)")
print(len(p), "intervals", p.ts.min(), "to", p.ts.max())
