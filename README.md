# MarketPulse – Stock Market Monitoring & Alert System

A modular Python project that polls stock prices from a REST API, stores history in SQLite,
fires price/percentage alerts, and shows everything in a Streamlit dashboard.

## Features
- **REST API integration** – Yahoo Finance chart endpoint (no API key) with timeout + retry/backoff; offline `demo` provider for testing
- **SQLite storage** – watchlist, historical prices, alert rules, alert history
- **Alert engine** – `above`, `below`, `pct_up`, `pct_down`; each rule fires once until the condition clears (no spam)
- **Streamlit dashboard** – live metrics, price chart, manage watchlist & rules, alert history
- **Modular code, logging, error handling** – rotating log file, one failing symbol never stops the loop
- **Unit tests** with pytest

## Project structure
```
config.py       settings (env-var overridable)
logger.py       console + rotating file logging
api_client.py   market data providers (Yahoo, Demo)
database.py     SQLite layer
alerts.py       rule evaluation + AlertEngine
monitor.py      polling loop + CLI
app.py          Streamlit dashboard
tests/          pytest suite
```

## Setup
```bash
pip install -r requirements.txt
```

## Usage
```bash
# CLI
python monitor.py add RELIANCE.NS TCS.NS INFY.NS
python monitor.py rule RELIANCE.NS above 3000
python monitor.py rule TCS.NS pct_down 2
python monitor.py run                    # poll continuously (Ctrl+C to stop)
python monitor.py run --once             # one cycle
python monitor.py run --provider demo    # offline demo data

# Dashboard
streamlit run app.py
```
NSE symbols use the `.NS` suffix (e.g. `RELIANCE.NS`); Nifty 50 index is `^NSEI`.

## Configuration (environment variables)
| Variable | Default | Meaning |
|---|---|---|
| `MARKETPULSE_PROVIDER` | `yahoo` | `yahoo` or `demo` |
| `MARKETPULSE_INTERVAL` | `60` | polling seconds |
| `MARKETPULSE_DB` | `./marketpulse.db` | SQLite file |
| `MARKETPULSE_LOG` | `./marketpulse.log` | log file |

## Tests
```bash
pytest -q
```

## Notes
The Yahoo endpoint is unofficial and may change or rate-limit; swap in another source by
subclassing `MarketDataProvider` in `api_client.py`. This project is for learning/monitoring only, not financial advice.
