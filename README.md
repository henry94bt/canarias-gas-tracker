# Canarias Gas Tracker

Daily fuel prices for every petrol station in the Canary Islands, from official data: a validated historical dataset, a static website that works out whether a detour is worth it, and Telegram alerts.

**[Open the website](https://henry94bt.github.io/canarias-gas-tracker/)** · [Telegram channel](https://t.me/gasolinacanarias) (in Spanish) · [Documentación en español](README.es.md)

![Map with the price of each petrol station in the Canary Islands](docs/capturas/mapa.png)

## Problem statement

Spain's Ministry for the Ecological Transition publishes every station's price, but as raw data for one moment. It does not answer what a driver asks: which station is cheapest *for my route*, is it worth the detour, and how have prices changed?

## Data sources

- **[Geoportal de Gasolineras](https://geoportalgasolineras.es/)**, the Ministry's official API: current prices and past days.
- **OpenStreetMap**, through OSRM for driving routes and Nominatim for addresses.
- **BOE and BOC**, the official gazettes, for the tax breakdown. Reviewed by hand in `web/fiscal.json`.

## Tech stack

Python 3.12+, pandas, Parquet (PyArrow), Pillow, pytest and Ruff. JavaScript without a framework and Leaflet on the website. GitHub Actions and GitHub Pages.

## Architecture

```mermaid
flowchart LR
  API[Ministry API] --> V[Validation] --> P[(One Parquet<br/>file per day)]
  V --> Q[Quality log]
  P --> J[JSON] --> W[Static website]
  P --> T[Telegram alerts]
  P --> R[Weekly image]
```

There is no server and no database to pay for: Git stores one small Parquet file per day, and earlier files are never rewritten. Modules and the reason for each decision: [docs/arquitectura.md](docs/arquitectura.md) (in Spanish).

## Data workflow

1. **Extract.** Requests with retries, and a check that the response is complete.
2. **Validate.** Impossible prices are discarded and logged. Suspicious ones are kept, marked `revisar` and left out of averages, rankings and alerts.
3. **Store.** One row per day, station and fuel. Running a day again replaces it without duplicates.
4. **Recover.** Missing days are requested from the official history and marked with their origin. Nothing is interpolated.
5. **Publish.** JSON for the website, alerts and a weekly image for review.

## Key features

- **Route calculator:** adds the cost of the detour to the price at the pump, and says so when it is not worth it.
- **Canary Islands against mainland Spain**, with the tax difference explained.
- **Telegram:** personal price alerts and a daily message on a public channel.
- **Integrity tools:** verification, backup and restore commands with file hashes.

![Petrol stations on a route, sorted by total cost](docs/capturas/ruta.png)

## Results and insights

As of 23 December 2026:

- **254 consecutive days without gaps**, from 14 April 2026: 467,688 prices from 505 stations and 7 fuels. Of those, 463,980 were recovered from the official history.
- **Where you fill up matters.** Petrol 95 ranged from €1.135 to €1.619 per litre across the islands on the same day.
- **Smaller islands pay more.** The median was €1.599 in El Hierro and €1.589 in La Gomera, against €1.349 in Lanzarote.

These are one day's prices. The website shows the current ones.

## Installation and execution

```bash
git clone https://github.com/henry94bt/canarias-gas-tracker.git
cd canarias-gas-tracker
python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

python -m gastracker actualizar        # download today's prices
python -m http.server                  # open http://localhost:8000
```

The Ministry's API may refuse connections from data centres ([diagnosis](docs/diagnostico-api.md)). The history is in the repository, so you can explore it without downloading anything:

```python
import pandas as pd

pd.read_parquet("datos/historico/2026")
```

All commands, settings and the dataset schema: [README.es.md](README.es.md).

### Tests

```bash
ruff check . && ruff format --check .
pytest -n auto
```

164 tests with simulated responses: any attempt to reach the internet fails. Those for the website's calculations need Node.

## Project structure

```
gastracker/          Python package: API, validation, storage, alerts, ranking
web/, *.html         website; reads the JSON files
datos/               Parquet history, averages, quality log and JSON
config/              thresholds, retries and price ranges
tests/               pytest, including the JavaScript calculations
herramientas/        daily download and screenshots
docs/                architecture and operation, in Spanish
```

## Limitations

- GitHub Actions cannot reach the API, so a scheduled task on a personal computer downloads the prices. If it is off, the day is recovered later.
- The source does not say when each station changed its price.
- Averages are not weighted by litres sold and ignore loyalty discounts.
- Weekly data only for mainland Spain up to 22 December 2026.

## Future improvements

- A download that does not depend on a personal computer.
- Studying how fast stations pass on price changes, now that there is a daily history.

## Licence and attribution

Code under the [MIT licence](LICENSE). Prices: Ministerio para la Transición Ecológica y el Reto Demográfico, which neither takes part in this project nor endorses it. Maps and routes: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors. Leaflet (BSD-2), Leaflet.markercluster (MIT) and the Barlow typeface (OFL).
