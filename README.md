# Shrinkflation Detective

Shrinkflation Detective is a local-first student project for recording product package sizes and prices, comparing dated observations, and reviewing transparent alerts. It does not use a paid API, an LLM, machine learning, or an internet connection.

## Run locally

Requires Python 3.10 or newer.

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open the local address printed by Streamlit. The SQLite database is created at `data\shrinkflation.db` on first launch. To store it elsewhere, set `SHRINKFLATION_DB` to a database file path before starting the app. No account, API key, or network access is needed after dependencies are installed.

Run the automated tests:

```powershell
python -m pytest
```

## Features

- Record a product's brand, package quantity and unit, shelf price and currency, retailer, date, optional notes, and optional package-label image.
- Normalize grams to kilograms, millilitres to litres, and supported counts to items; calculate price per kg, litre, or item.
- Inspect product history and an interactive chart of normalized package quantity and unit price.
- Review rule-based findings, the exact observations and arithmetic, confidence factors, and a suggested next action.
- Configure the unit-price alert threshold in the sidebar (default: 5%). The threshold applies only when an increase is strictly greater than the selected percentage.
- Import the downloadable CSV template with row-specific validation. The import is all-or-nothing if any row is invalid. Export observations and current findings as CSV.
- Keep synthetic examples visibly separate from user observations. Demo data is inserted only when the user explicitly selects the dashboard action to load it.
- Review genuine screenshots captured from the running app under `screenshots\`.

## Product identity and data handling

Each product profile has its own ID. Select that profile when adding observations; the app never merges profiles based on similar names. CSV rows can refer to an existing profile ID, whose name and brand must match; rows without an ID create separate profiles, including when names repeat. Comparisons are scoped to a profile and require a matching quantity dimension, currency, and retailer. Retailers remain visible in the history.

User records and synthetic demo records have separate source labels and can be filtered in the sidebar. The default database is local and is not uploaded. Export files are generated only when downloaded by the user.

## Agent rules and limitations

The “agent” is a deterministic Python rules module, not a trained model or autonomous online service. It compares each profile's latest observation with its nearest earlier observation at the same retailer, in the same currency and quantity dimension:

1. A smaller package quantity is reported as **Possible size reduction**. It is not proof of intent or cause.
2. A unit-price increase strictly above the configured percentage is reported as a **Unit price increased** finding when package size did not decrease. The finding is not called shrinkflation.
3. If neither condition is met, the result is **No significant change**.
4. If there is no earlier comparable observation, the result is **Insufficient evidence**.

Confidence is a transparent score built from explicit product-ID, brand, size-dimension, retailer matches, and the number of comparable observations. It is not a probability. The dashboard's counts describe findings on the latest observation per profile, not verified market-wide events.

The app does not infer a product match from a name, convert between currencies, account for discounts/taxes, determine whether a price is temporary, or establish manufacturer intent. Dates, quantities, units, and prices must be entered accurately. Store prices can vary by location and time.

## Project layout

```text
app.py                    Streamlit entry point
shrinkflation/
  agent.py                Transparent comparison rules
  csv_io.py               CSV validation/import/export
  database.py             SQLite schema and operations
  normalization.py        Unit conversion and unit-price math
  ui.py                   Streamlit pages and charts
tests/                    Focused automated tests
PROJECT_REPORT.md         Student project report
screenshots/              Genuine running-app screenshots
```
