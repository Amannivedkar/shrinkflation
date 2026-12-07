# Shrinkflation Detective — Project Report

## Abstract

Shrinkflation Detective is a local-first application for recording dated product-package observations and examining changes in package quantity and unit price. A Streamlit interface writes records to SQLite, Pandas prepares history views, and Plotly displays normalized quantity and unit price. Its comparison agent uses explicit, reviewable rules; it does not claim to use machine learning, a large language model, or external data.

## Motivation and problem

Package sizes and shelf prices can change over time, making it difficult for shoppers to compare value. A price increase is not by itself shrinkflation, and a smaller package does not establish intent. Shoppers need a dated record, a consistent unit-price calculation, and an explanation of what evidence is and is not comparable.

## Objectives and scope

- Record product identity, quantity and unit, price and currency, retailer, date, optional notes, and optional package image.
- Convert grams to kilograms, millilitres to litres, and supported counts to items before calculating unit price.
- Compare only observations attached to the same explicitly selected product profile.
- Explain possible size reductions separately from unit-price increases; disclose missing or mismatched comparison evidence.
- Provide product history, dashboard summaries and charts, CSV validation/import/export, and opt-in synthetic examples.
- Work locally with Python, Streamlit, SQLite, Pandas, and Plotly; no API keys or paid services.

This project is a personal record-keeping aid, not a price database, a product-identity service, or proof of a manufacturer's intent.

## Tools and technologies

| Component | Use |
|---|---|
| Python 3.10+ | Application logic and the comparison agent |
| Streamlit | Local interactive pages and forms |
| SQLite | Product profiles and dated observations, including optional image bytes |
| Pandas | Tabular product-history view |
| Plotly | Interactive quantity and unit-price chart |
| pytest | Focused tests for calculations, rules, and CSV validation |

Dependency versions are specified in `requirements.txt`. The Python standard library supplies SQLite, CSV parsing, date validation, and unit conversion support.

## Architecture

```text
app.py
  -> shrinkflation/ui.py
       -> database.py       SQLite products, observations, demo records
       -> normalization.py unit conversions and unit-price calculation
       -> agent.py         comparison categories, evidence, confidence
       -> csv_io.py        strict validation and import/export
       -> Pandas / Plotly  history table and chart
```

The UI, persistence, normalization, CSV handling, and rule-based agent are in separate modules. Product profiles have generated IDs; users choose a profile explicitly rather than matching names automatically.

## Agent workflow and rules

1. Read the observations recorded for one explicit product ID.
2. Select the most recent observation and sort dated records chronologically. Invalid dates are rejected rather than ignored.
3. Seek an earlier observation with the same product ID, brand, quantity dimension, currency, and retailer. A missing comparable pair yields **Insufficient evidence** and suggests another observation.
4. Normalize package quantity to kilograms, litres, or items. Calculate `unit price = shelf price / normalized quantity`.
5. If quantity decreased, report **Possible size reduction**. If the unit price also crossed the configured threshold, explain that separately in the same finding; this does not establish intent.
6. If quantity did not decrease but unit price increased strictly above the threshold, report **Unit price increased**, not shrinkflation. Otherwise report **No significant change**.
7. Show dates, entered quantities, retailers, unit-price arithmetic, threshold, confidence factors, and a next action.

The confidence score is a transparent rule-based score, not a probability. It allocates points for an exact product-ID match, matching brand, matching size dimension, matching retailer, and the number of comparable observations. The default unit-price threshold is 5%; users may change it in the sidebar for the current app session. A finding exists only for the latest record per product profile.

## Database design

The default SQLite file is `data\shrinkflation.db` and can be relocated with `SHRINKFLATION_DB`.

- `products`: generated product ID, product name, brand, and a synthetic-demo flag.
- `observations`: generated observation ID, product foreign key, entered quantity and unit, normalized quantity and dimension, price and currency, retailer, ISO date, optional notes/image, and a synthetic-demo flag.

SQLite foreign-key checks and positive-value constraints protect stored records. Demo rows are synthetic, are only created through an explicit dashboard action, and remain filterable from user records.

## Implementation summary

- Dashboard with scoped counts, recent findings, product selector, and size/unit-price chart.
- Add-observation form with product selection or explicit profile creation and optional image.
- Product history showing dates, retailers, entered sizes, normalized unit prices, and a two-axis interactive chart.
- Findings view with category, values, dates, calculation/rule, confidence rationale, and next action.
- CSV template and all-or-nothing row validation; product IDs must exist and match their exact profile identity. Rows without IDs create distinct profiles instead of merging by name.
- Observation and finding CSV exports.
- Synthetic data for a small coffee/cereal example, visibly distinguished from user observations.

## Test approach and results

Focused automated tests cover supported unit conversion, unit-price calculations, invalid quantity/unit handling, size-reduction and price-only categories, threshold boundaries, missing or retailer-mismatched evidence, product-ID isolation, invalid dates, CSV row diagnostics, exact CSV product identity, and no-name-merge imports.

**Results:** `python -m compileall -q app.py shrinkflation tests` completed successfully, and the final `python -m pytest -q` run passed **24 tests**. The Streamlit health endpoint returned HTTP 200. Browser verification loaded the four-row synthetic dataset, rendered the dashboard and Plotly chart/history, reviewed the size-reduction finding, and created a user observation; the browser reported no page errors. Four 1440-by-1500 captures were generated from the real running app.

## Limitations

- Records and thresholds are local to the configured database/session; there is no shared or official product catalogue.
- The app does not infer a product match from names, convert currencies, handle discounts or taxes, or determine why a package or price changed.
- Comparisons require matching product profile, size dimension, currency, and retailer; sparse data reduces confidence.
- A smaller package is labeled a possibility, and a shelf-price change is not by itself shrinkflation.
- Demo observations are synthetic examples for exercising the interface, not market evidence.

## Future improvements

- Persist per-user threshold settings and offer database backup/restore.
- Add explicit, user-confirmed product-profile linking with a visible audit trail.
- Support more unit conventions and clear conversion provenance.
- Add stronger validation for uploaded image content and size limits.
- Expand accessibility review and test the interactive pages with a browser-based test suite.

## Run instructions

1. Install Python 3.10 or later.
2. Create and activate a virtual environment.
3. Run `python -m pip install -r requirements.txt`.
4. Start with `python -m streamlit run app.py`.
5. In the browser, record observations or select **Load clearly labeled synthetic demo data** on the dashboard.

See `README.md` for Windows PowerShell commands and local database configuration.

## Screenshots

These are PNG captures of the actual local Streamlit app (not mockups). Coffee and cereal values shown in the dashboard and findings are clearly labeled **synthetic** and are not market evidence.

- [Dashboard](screenshots/dashboard.png)
- [Add observation form](screenshots/add-observation.png)
- [Product history and chart](screenshots/product-history.png)
- [Expanded agent findings](screenshots/agent-finding.png)
