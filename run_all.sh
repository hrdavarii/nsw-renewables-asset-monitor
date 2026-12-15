#!/usr/bin/env bash
# Full pipeline: download AEMO data, filter to NSW solar and wind farms, analyse, and write data/processed/*.json
# Needs Python 3.11+ (pip install -r requirements.txt), curl, unzip and internet access. Takes about 12 minutes and 1.9 GB of disk.
# Usage: bash run_all.sh [END_MONTH]   e.g. bash run_all.sh 2026-11  (default 2026-10). The window is the 12 months ending there.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")" && pwd)
export END_MONTH=${1:-${END_MONTH:-2026-10}}
mkdir -p "$ROOT/work" && cd "$ROOT/work"
S="$ROOT/scripts"

bash "$S/download.sh"

# 1. Unit list: NSW generators whose energy source is Solar or Wind
python3 "$S/meta.py" raw nsw_units.csv
python3 -c "import pandas as pd; m=pd.read_csv('nsw_units.csv'); m[m.CO2E_ENERGY_SOURCE.fillna('').str.contains('Solar|Wind', case=False)].to_csv('re_units.csv', index=False)"

# 2. Filter the big monthly files to those units (only months in the window; older results are removed)
rm -rf pq pq_load pq_cl && mkdir -p pq pq_load pq_cl
for ym in $(python3 "$S/period.py"); do
  k=${ym/:/}
  python3 "$S/extract.py" "raw/DISPATCH_UNIT_SCADA_$k.zip" re_units.csv "pq/DISPATCH_UNIT_SCADA_$k.parquet"
  python3 "$S/extract2.py" load "raw/DISPATCHLOAD_$k.zip" re_units.csv "pq_load/DISPATCHLOAD_$k.parquet"
  python3 "$S/extract2.py" cl "raw/CLUSTER_$k.zip" re_units.csv "pq_cl/CLUSTER_$k.parquet"
done
python3 "$S/prices.py"

# 3. Analysis
python3 "$S/analyse2.py" > analyse.log
python3 "$S/status.py" > status.log
python3 "$S/locations.py" > locations.log
python3 "$S/weather.py" > weather.log
python3 "$S/weather_adjust.py" > weather_adjust.log
python3 "$S/build_data.py" > build.log
python3 "$S/extend.py" > extend.log

cp out/*.json "$ROOT/data/processed/"
echo "Done: $ROOT/data/processed"
