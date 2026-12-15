#!/usr/bin/env bash
# Download 12 months (Nov 2025 - Oct 2026) of AEMO MMSDM monthly archive files into ./raw
# Source: https://nemweb.com.au/Data_Archive/Wholesale_Electricity/MMSDM/  (about 1.9 GB in total)
set -euo pipefail
mkdir -p raw && cd raw
BASE=https://nemweb.com.au/Data_Archive/Wholesale_Electricity/MMSDM
MONTHS="2025:11 2025:12 2026:01 2026:02 2026:03 2026:04 2026:05 2026:06 2026:07 2026:08 2026:09 2026:10"

get() {  # get <year> <month> <AEMO table> <local name>
  local y=$1 m=$2 t=$3 n=$4
  local url="$BASE/$y/MMSDM_${y}_${m}/MMSDM_Historical_Data_SQLLoader/DATA/PUBLIC_ARCHIVE%23${t}%23FILE01%23${y}${m}010000.zip"
  [ -s "${n}_${y}${m}.zip" ] || curl -sf --retry 3 -o "${n}_${y}${m}.zip" "$url"
  echo "${n}_${y}${m}.zip"
}

# Unit registration tables (latest month only)
for t in DUDETAILSUMMARY GENUNITS DUALLOC STATION DUDETAIL; do get 2026 10 $t $t; done

# Monthly tables
for ym in $MONTHS; do
  y=${ym%:*}; m=${ym#*:}
  get $y $m DISPATCH_UNIT_SCADA DISPATCH_UNIT_SCADA      # 5-minute output of every unit
  get $y $m DISPATCHLOAD DISPATCHLOAD                    # UIGF (available output), dispatch targets
  get $y $m INTERMITTENT_CLUSTER_AVAIL CLUSTER           # inverters / turbines reported available
  get $y $m DISPATCHPRICE DISPATCHPRICE                  # 5-minute regional prices
done
