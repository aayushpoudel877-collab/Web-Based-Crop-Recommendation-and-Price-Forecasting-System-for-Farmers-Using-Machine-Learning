# Kalimati price data import guide

This guide describes the normalized CSV contract accepted by the MeroKrishi backend. It does not certify that a dataset is current, complete, accurate or licensed for redistribution.

## 1. Prepare and verify the source

Before importing a file:

1. Confirm the publisher and the dataset-specific license.
2. Record the source URL, retrieval date and geographic market.
3. Confirm prices are wholesale observations and are expressed per kilogram.
4. Preserve the original source file separately; do not edit it to fit the import schema.
5. Normalize a working copy and review its row counts, missing values, duplicate keys and date range.

The existing committed Kalimati selected dataset is historical and ends on 2021-05-13. Do not use it to represent today's prices. The forecast endpoint will refuse to forecast when the latest observation is more than 30 days old.

## 1A. Current official source and historical extensions

- **Official daily board list:** [Kalimati Fruits and Vegetable Market Development Board — collected daily wholesale prices](https://kalimatimarket.gov.np/price). The official page displays its market date, commodity, unit, minimum, maximum and average. The board's current publication is a valid primary source for a dated daily import, but it includes non-kilogram units (for example, per-dozen or per-piece); import only the rows explicitly measured per kilogram unless a separately documented conversion is justified.
- **Official price-history interface:** [Kalimati price history](https://kalimatimarket.gov.np/price-history) provides from/to date and commodity selection and describes a six-month trend view. Its page does not expose a documented bulk CSV export contract in the public page content. Do not build an undocumented scraper or assume a public API until its request contract and permission are confirmed.
- **Monthly historical extension:** [Open Data Nepal — Kalimati annual books, monthly prices and arrivals, FY 2078/79–2080/81 (2021/22–2023/24)](https://opendatanepal.com/dataset/kalimati-market-annual-books-monthly-prices-and-arrivals-of-fruits-and-vegetables-fy-2078-/3a63af3e-c850-40c9-ae28-022d6388d17d). This includes a separate CSV resource for monthly wholesale prices. It is useful for monthly trend research, but monthly averages are not daily min/max/average observations and must not be loaded into the daily `price_records` table. Model it separately if monthly forecasting is approved.
- **Secondary daily re-publications:** treat any third-party mirror or scraped archive as a secondary source. Verify each file's provenance, date coverage, units, duplicate policy, missingness and license against the official board before importing.

The official board page was reviewed on 2026-12-05. A current one-day price bulletin does not by itself provide enough history for forecasting; the API requires at least 30 valid observations and disables forecasts from data older than 30 days.

## 2. CSV schema

Use UTF-8 CSV with this header:

```csv
commodity,date,unit,minimum_npr,maximum_npr,average_npr,grade,source_record_id
```

| Column | Required | Rule |
|---|---|---|
| commodity | Yes | 1–120 characters; preserve the source label |
| date | Yes | ISO date, `YYYY-MM-DD` |
| unit | Yes | `kg`, `kilogram` or `kilograms` only |
| minimum_npr | Yes | Finite, non-negative decimal |
| maximum_npr | Yes | Finite, non-negative decimal |
| average_npr | Yes | Finite decimal between minimum and maximum |
| grade | No | Up to 80 characters; blank when source has no grade |
| source_record_id | No | Source row identifier; deterministic key is generated if blank |

The importer stores unit `NPR/kg`. It does not convert per-dozen, per-quintal, per-piece or other units. Convert only when the source provides a defensible conversion rule, and document that rule outside the import.

## 3. Import as an administrator

Authenticate using an administrator account and upload the CSV as multipart form data:

```bash
curl -X POST "http://localhost:8000/api/v1/admin/prices/upload" \
  -H "Authorization: Bearer $MEROKRISHI_ADMIN_TOKEN" \
  -F "file=@market_prices.csv;type=text/csv" \
  -F "source_name=Kalimati verified daily prices" \
  -F "source_url=https://example.org/dataset"
```

Replace the example source URL with the actual publisher URL. Do not use the example URL as a real source.

Limits: 10 MiB and 50,000 data rows per request. The complete upload is validated before insertion. Any malformed row rejects the full file. Identical observations already in the database are skipped. A different price for an existing commodity/grade/market/date key rejects the full import; the endpoint never overwrites that observation. Successful imports return the SHA-256 checksum and create an administrator audit event.

## 4. Verify imported data

- `GET /api/v1/prices/vegetables` lists available commodity/grade combinations and their observed date ranges.
- `GET /api/v1/prices/{commodity}/history` returns stored observations in reverse chronological order.
- Check the returned `data_through_date` and source name before using values in a report.
- Compare imported row counts and checksums with the original source and the import response.

## 5. Forecast behavior

`GET /api/v1/prices/{commodity}/forecast?horizon=7` requires at least 30 observations and a latest observation no older than 30 days. It currently uses a persistence baseline (the latest observed average price), not a fitted Random Forest. Each forecast run and its forecast points are stored with a dataset checksum and model-version record.

A seven-day response is not evidence that seven-day accuracy has been validated. The project still needs a rolling-origin seven-day backtest and recent verified market data before forecasts can be presented as decision-grade guidance.
