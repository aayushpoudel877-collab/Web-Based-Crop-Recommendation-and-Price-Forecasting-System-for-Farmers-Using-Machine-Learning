# Dataset provenance

The project includes complete source data for the first research phase, plus a normalized extract used by the current validation pipeline. Keep the original source separate from processed files.

## Crop recommendation benchmark

- File: `raw/crop_recommendation.csv`
- Original dataset listing: [Kaggle Crop Recommendation Dataset by Varshita Nalluri](https://www.kaggle.com/datasets/varshitanalluri/crop-recommendation-dataset)
- Downloaded copy: [PAIshanMadusha/crop-recommendation-model](https://github.com/PAIshanMadusha/crop-recommendation-model/blob/main/dataset/Crop_recommendation.csv)
- Records: 2,200; features: N, P, K, temperature, humidity, ph, rainfall; target: label; 22 crop classes.
- The public benchmark is not verified farm-level measurements from Nepal, and should not be described as locally validated advice.
- The dataset listing is reported as MIT licensed in third-party catalogues. Confirm the Kaggle dataset's current license before final submission.

## Kalimati wholesale prices

### Complete source archive

- Files: `raw/kalimati_source_parts/part_01.csv` through `part_20.csv`
- Each part is a CSV and repeats the original header. The files together preserve the complete source mirror dataset in source order.
- Records: 197,161; commodities: 132; source columns: `SN,Commodity,Date,Unit,Minimum,Maximum,Average`.
- Rebuild the original single CSV from `backend/` using `python -m scripts.merge_kalimati_parts`. Output: `data/raw/kalimati_tarkari_full_2013_2021.csv`.
- Market authority: Kalimati Fruits and Vegetable Market Development Board, Kathmandu.
- Dataset portal: [Open Data Nepal — Kalimati Tarkari Dataset](https://opendatanepal.com/dataset/kalimati-tarkari-dataset)
- Public source copy used to obtain the records: [Falsegen1288/SIH_PROJECT](https://github.com/Falsegen1288/SIH_PROJECT/blob/2b90f7ae64f6a7c37a1fc1367620f58cc50a4af5/data/kalimati_tarkari_dataset.csv)
- The selected mirror's historical records end on 2021-05-13. This is not a live/current price feed.

### Normalized extract used by tests and initial analysis

- File: `raw/kalimati_prices_selected_2013_2021.csv`
- 10,734 records for four commodity grades: Tomato Big (Nepali), Onion Dry (Indian), Carrot (Local), and Cabbage (Local).
- Date coverage: 2013-06-16 to 2021-05-13; unit: Kg; prices are reported minimum, maximum and average values in NPR.
- This is wholesale data from one Kathmandu market, not retail prices or prices for all of Nepal.

### License and use

The Open Data Nepal portal displays a general CC BY 4.0 notice. Confirm the specific dataset's license and attribution requirements before redistribution outside this project; the portal's general notice may not override a dataset-specific license.

## Recent Nepal crop statistics (through FY 2024/25)

- File: `raw/nepal_agriculture_yearbook_observations_2023_2025.csv`
- Contents: 5,860 long-format observations from MoALD agricultural yearbook tables; fiscal-year series range from 2010/11 through 2024/25, including 2023/24 and 2024/25.
- Columns preserve source table and PDF page, source edition, fiscal year (BS and AD), administrative level, province/district labels, crop, indicator, value, unit and `qa_note`.
- Official source books: [2080/81 (2023/24)](https://moald.gov.np/content/307/statistics-information-on-nepalese-agriculture-2080-81/) and [2081/82 (2024/25)](https://moald.gov.np/content/500/statistics-information-on-nepalese-agriculture-2081-82/).
- This is a third-party extract from [Nepal Open Farm Data](https://github.com/ashiskharel/nepal-open-farm-data/tree/82f077ae5fb3a6dcf9edf4b3d75b674815db4763), not a ministry-issued CSV. Upstream declares CC BY 4.0. See [attribution and provenance](raw/NEPAL_AGRICULTURE_YEARBOOK_ATTRIBUTION.md).
- Use for district/province/national crop area and production context. It is **not** plot-level soil/weather data and must not be treated as a direct label for the existing crop recommendation model. Review non-empty `qa_note` values against the PDF before relying on a row.

**Price-data status:** the existing selected daily Kalimati price file still ends on 2021-05-13. Research identified a public daily archive extending to September 2023 and official 2080/81 (2023/24) annual market-book monthly price tables, but those are a different data format and must be sourced, rights-checked and audited separately. Do not claim the daily price dataset now covers 2024/25.

## Resource catalog and reproducible cleaning

- [Resource catalog](RESOURCE_CATALOG.md): Nepal soil/crop APIs, market data, weather and licensing notes.
- [Data and model preparation plan](../docs/ML_DATA_AND_TRAINING_PLAN.md): candidate algorithms, validation, leakage prevention and next steps.
- [Processed data folder](processed/README.md): generated outputs and integrity report.

Run from `backend/` to prepare a cleaned kg-only Kalimati series while preserving raw parts:

```bash
python -m scripts.prepare_kalimati_dataset
```

The script writes cleaned, excluded-non-kg and rejected-row CSVs plus source/output SHA-256 metadata. Review its report before using the output for modelling.

## Import verified market observations into the application

See [Kalimati price data import guide](../docs/PRICE_DATA_IMPORT.md) for the exact CSV schema, source checks, administrator upload endpoint, idempotency rules and stale-forecast safeguards. The import API accepts normalized CSV only; it does not fetch or certify a current data source.

## Reproduce and validate

From `backend/`:

```bash
python -m scripts.merge_kalimati_parts
python -m app.ml.datasets
python -m pytest -q
```

The validation report applies to the selected normalized extract. The full source archive is retained unmodified and is not treated as clean model input until each commodity's units, grades and missingness are reviewed.
