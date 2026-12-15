# Data source and credit

The MIT licence in `LICENSE` covers the code only. The data in `data/processed/` is derived from AEMO material, as described below.

The input data comes from the **Australian Energy Market Operator (AEMO)**, MMSDM monthly archive on NEMWeb:
https://nemweb.com.au/Data_Archive/Wholesale_Electricity/MMSDM/

AEMO gives general permission to use AEMO material for any purpose with accurate and appropriate attribution of the material and of AEMO as its author:
https://aemo.com.au/privacy-and-legal-notices/copyright-permissions

The files in `data/processed/` are **derived** from AEMO data by the scripts in this repository. The calculations, ratings and opinions are the author's, not AEMO's. Raw AEMO files are not stored here; `scripts/download.sh` fetches them.

Weather data: hourly modelled sunshine and 100 m wind speed from the **Open-Meteo** Historical Forecast API (https://open-meteo.com/), licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Values are used to build the weather-adjusted output in `farms.json` and `monthly.json`; they are not stored here.

Farm coordinates: the station list published in the **OpenElectricity** repository (https://github.com/opennem/opennem). Farms not in that list are placed at their AEMO-registered town using Open-Meteo's geocoding service.

`data/processed/evidence.json` lists public news and analyst reports with links. Their content belongs to their publishers.

`data/processed/actions.json` contains **proposed** actions written from the analysis. They are not real actions at any site.

## Third-party code

The web page (`docs/index.html`) includes the d3 library (version 7.9.0, ISC licence, Copyright Mike Bostock). See `dashboard/d3-LICENSE.txt`.
