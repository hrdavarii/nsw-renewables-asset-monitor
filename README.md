# NSW Renewables Asset Performance Monitor

An asset manager's view of 67 solar and wind farms in New South Wales, built from 12 months of public AEMO market data (November 2025 – October 2026).

It answers the questions an owner's asset manager asks every month:

- Which farms are under-performing, and is the cause **equipment** or the **grid**?
- How much energy and revenue is being lost, and where?
- Which farms carry the most risk, and what should be checked first?
- Are O&M contractors keeping equipment available?

**Dashboard (web page, no sign-in):** https://hrdavarii.github.io/nsw-renewables-asset-monitor/

**Dashboard (Claude version):** https://claude.ai/artifact/YcQaVWL68qF92ZTWQPSrq8

Author: **Hamidreza (Hamid) Davari**, asset management and reliability engineer (CAMA2). Built with the help of an AI assistant (Claude). The method, checks and conclusions are reviewed by the author.

---

## Key findings

| Finding | Value |
|---|---|
| Farms analysed | 67 units above 5 MW (46 solar, 21 wind) |
| Status in Aug–Oct 2026 | 5 Red, 17 Amber, 37 Green, 8 new / limited data |
| Estimated lost output at the 5 Red farms, Aug–Oct | 104,695 MWh, about $6.6M at NSW spot prices |
| Energy not delivered, 59 rated farms, 12 months | 18.5% of expected: 7.9% grid limits, 6.7% below a typical farm, 3.9% at negative prices |
| Farms losing 20% or more of output to grid limits | 10 |
| Weather check, Aug–Oct | 4 of 5 Red farms confirmed after removing weather; 7 of 17 Amber farms look normal once weather and site are allowed for |

Examples:

- **Finley Solar Farm:** in line with peers in December 2025, then at about half of its peers or less every month from January to October 2026. The owner's own reports to AEMO show most inverter capacity unavailable. Equipment, not grid.
- **Manildra Solar Farm:** 42% of possible output lost to grid limits. Public reports have described heavy curtailment at Manildra for years.
- **Silverton Wind Farm:** about two thirds of turbines reported available over the year, with whole-site stops of more than a day in September and October.

Causes are *likely*, not confirmed: the site's own fault records would confirm them. See `data/processed/evidence.json` for public reports that support or give context to each finding.

---

## Method in plain words

1. **Output vs peers.** Each 5 minutes, a farm's available output (AEMO's UIGF) is divided by its capacity, then compared with the median of all full-year NSW farms of the same type at the same time. 100 = a typical farm. Weather affects all farms alike, so this removes most of it.
2. **Equipment or grid?** Available output minus actual output = curtailment. Curtailment when the NSW price is zero or above is counted as **grid limits**. Curtailment at negative prices is counted separately as a **commercial** choice.
3. **Equipment availability.** The share of inverters or turbines the owner reported as available (AEMO's INTERMITTENT_CLUSTER_AVAIL).
4. **Status.** Red if output vs peers in Aug–Oct is below 80, October is below 95, and there is equipment evidence (reported availability below 85%) or output is below 60. Amber for smaller or older problems. Farms with under 10 months of data are marked New / limited data.
5. **Lost value.** The gap between what the farm made available and its own good level (90th percentile month for solar, 75th for wind), summed over Aug–Oct so month-to-month ups and downs cancel, and priced at the NSW spot price the farm earned.
6. **Energy breakdown.** Expected = delivered + grid loss + negative-price loss + the yearly gap to a typical farm.
7. **Risk.** Likelihood (months below 80 in the last 6) × consequence (yearly value of the current gap), each scored 1–5.
8. **Weather check.** Each hour, the farm's available output is matched to modelled sunshine (solar) or 100 m wind speed (wind) at the site, from Open-Meteo. The farm's own good curve is the 90th percentile of its output at each weather level over 12 months. Weather-adjusted output = available ÷ what that curve expects, scaled so the middle rated farm of the same type in the same period is 100. Because each farm is compared with itself, weather, site and design cancel out. Red and Amber farms are then marked Confirmed (under 85), Partly (85–94) or Not confirmed (95 or more).
9. **Data confidence.** High, Medium or Low, by how complete the farm's availability reporting is.

All rules are in the scripts, with comments at the top of each file.

---

## ISO 55001:2024 mapping

| Clause | What the monitor does |
|---|---|
| 4.5 Asset management decision-making | Repair-or-wait calculator based on lost revenue |
| 6.1 Actions to address risks and opportunities | Risk matrix for every rated farm |
| 6.2 Asset management objectives | Portfolio targets for output, grid loss and availability |
| 7.6 Data and information | Data confidence per farm; outside evidence with links |
| 8.3 Externally provided services | O&M contractor scorecard on equipment availability |
| 9.1 Monitoring, measurement, analysis and evaluation | Status, energy breakdown, monthly trends, new-asset ramp-up |
| 10.2 Nonconformity and corrective action | Farm reports and action register |
| 10.3 Predictive action | Repeat-fault check and early warning from monthly trends |

---

## Limitations

- "Output vs peers" mixes equipment, design (fixed panels vs trackers) and site. A low value is a reason to look, not proof of a fault.
- UIGF is a forecast of available output, not a measurement.
- Reported equipment availability counts all unavailable equipment, including planned work, so it reads lower than contract availability. Some owners report only on some days.
- Lost value uses spot prices only. It leaves out contract (PPA) prices and green certificates.
- Weather is modelled (Open-Meteo historical forecast data), not measured at the site. 17 farms are placed at their nearest town, so their weather is approximate.
- The weather check compares a farm with its own best hours. A fault that lasts nearly all year lowers that curve, so the check can understate a long-running problem (Finley still shows clearly).
- Example targets (90, 20%, 95%) are illustrations, not contract terms. Proposed actions are suggestions, not real site actions.

---

## How to run

Needs Python 3.11+, `curl`, `unzip` and internet access (AEMO, Open-Meteo, GitHub), about 1.9 GB of disk and 12 minutes.

```bash
pip install -r requirements.txt
bash run_all.sh            # 12 months ending Oct 2026 (the published results)
bash run_all.sh 2026-11    # or any later month: the 12 months ending there
```

The window is set in one place, `scripts/period.py`. AEMO publishes each month's archive about 10–11 days after the month ends, so the analysis can be rolled forward every month.

Results are written to `data/processed/`:

| File | What it holds |
|---|---|
| `farms.json` | One row per farm: status, output vs peers, weather-adjusted output and weather check, availability, curtailment, energy breakdown, risk, data confidence |
| `monthly.json` | One row per farm per month |
| `evidence.json` | Public reports linked to findings |
| `actions.json` | Proposed actions for Red farms, each linked to an ISO 55001 clause |

Each JSON file is `{rows, meta}`; `meta` holds the inputs and the code that made it.

The web page in `docs/index.html` is a static copy of the dashboard with these results built in (the October 2026 snapshot). It needs no server or sign-in. Rebuild it with `python3 scripts/build_html.py`. GitHub Pages serves it from the `docs/` folder.

## Repository layout

```
run_all.sh            full pipeline
scripts/period.py     the 12-month window (END_MONTH)
scripts/download.sh   fetch AEMO monthly archive files
scripts/meta.py       list NSW solar and wind units with capacity
scripts/extract.py    filter 5-minute output to those units
scripts/extract2.py   filter available output (UIGF) and equipment availability
scripts/prices.py     NSW 5-minute prices
scripts/analyse2.py   peer comparison, curtailment split, outage runs
scripts/status.py     Red / Amber / Green and lost value
scripts/build_data.py farms.json and monthly.json
scripts/locations.py  farm coordinates (OpenElectricity list, else town lookup)
scripts/weather.py    hourly modelled sunshine and wind at each farm (Open-Meteo)
scripts/weather_adjust.py  weather-adjusted output per farm and month
scripts/extend.py     energy breakdown, risk, data confidence, weather check, evidence, actions
data/processed/       results
scripts/build_html.py static web page of the dashboard
dashboard/            page source for the web page (and d3, ISC licence)
docs/index.html       the web page served by GitHub Pages
```

## Credits

Data: Australian Energy Market Operator (AEMO), used under AEMO's copyright permissions with attribution. Weather data by [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0). Farm coordinates from the [OpenElectricity](https://github.com/opennem/opennem) station list. See `NOTICE.md`. Code: MIT licence.
