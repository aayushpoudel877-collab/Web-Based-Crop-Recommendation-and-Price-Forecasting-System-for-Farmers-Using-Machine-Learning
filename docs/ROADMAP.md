# Roadmap

Work through each phase in order. A phase is complete only when its evidence exists and checks pass. The project must follow the [BIT FYP guideline checklist](FYP_GUIDELINE_CHECKLIST.md).

## Phase 0 - Project setup

Backend entry point, health endpoint and CI quality workflow.

**Status:** Complete.

## Phase 1 - Requirements and design

Requirements FR1-FR10 and NFR1-NFR6, user stories, API paths, access roles, data fields, architecture and scope control were reviewed and merged.

**Status:** Documentation baseline complete. Update only when the proposal or supervisor approves a change.

## Phase 2 - Data

Committed source-based CSVs:
- Crop recommendation benchmark: 2,200 rows, 22 classes.
- Kalimati historical wholesale prices: 10,734 records, four commodity grades, 2013–2021.
- Supplementary Nepal agriculture yearbook observations: 5,860 records through FY 2024/25, with source/page and geographic-level metadata.
- Full Kalimati source mirror: 197,161 records in 20 source parts.

Validation code, provenance notes and a data quality report are included. The yearbook data is supplementary context, not plot-level model labels. Verify license terms and benchmark limitations before final submission. The selected Kalimati daily price extract ends on 2021-05-13; it is not a current market feed.

**Status:** Data acquisition, validation, provenance and supplementary national agriculture statistics are in place. Current market-price coverage and source-rights review remain open.

## Phase 3 - Crop model

The training code includes a Decision Tree baseline, Random Forest, stratified 80/20 holdout, 5-fold CV on training data, macro precision/recall/F1, accuracy, confusion matrix and top-three class ranking. CI trains the default crop model, verifies the generated artifact manifest and checksum, and uploads the crop metrics/manifest for review.

**Status:** Training pipeline, artifact validation and API integration are implemented and CI-tested. Measured benchmark results are recorded in `backend/reports/crop_model_evaluation.md`. Agronomic validity is not established: the benchmark is not verified Nepal farm-level data, and the class scores are uncalibrated. Model-domain validation and independent local evaluation remain open.

## Phase 4 - Price model

Train and evaluate selected vegetables using lag and calendar features, chronological splits and a previous-observation baseline. Forecasting is recursive for up to seven future calendar days.

**Status:** Model pipeline, chronological one-step backtest, recursive seven-day inference, training command and tests are implemented. CI executes the multi-commodity training script. The pipeline selects Random Forest only when it beats the persistence baseline on validation; otherwise it selects the baseline. The current evaluation selected the persistence baseline for all four grades. Add a genuine seven-day rolling-origin backtest before accepting seven-day forecast quality. The committed selected price history ends on 2021-05-13.

## Phase 5 - Backend and database

Build the API, PostgreSQL schema/migrations, authentication, recommendation history and admin upload/evaluation tools.

**Status:** PostgreSQL foundation (PR #12), authentication (PR #13), crop recommendation (PR #14) and authenticated farmer history (PR #16) are merged. This branch implements validated administrator CSV ingestion, public vegetable listing/history APIs and a persisted forecast API. The CSV importer validates the complete upload before insertion, stores provenance/checksum, skips identical rows and rejects conflicts rather than overwriting. Forecasts use the explicit persistence baseline and are disabled when the latest source observation is more than 30 days old. This branch remains subject to CI and PR review. Email verification, password reset and model-management/retraining APIs remain pending.

## Phase 6 - Frontend

Build React pages for crop inputs, results, price history/forecast, login, history and admin. Add English/Nepali labels and useful loading/error states.

**Status:** Not implemented. No frontend source directory is currently present.

## Phase 7 - Integration and deployment

Connect the UI, API, database and models. Test authorization, invalid inputs, missing data and performance. Deploy and document setup.

**Status:** Not implemented. The repository currently has no production deployment configuration.

## Phase 8 - FYP documentation and final release

Prepare SRS, UML/DFD/ERD, model report, test report, user/deployment guide, APA final report and presentation. Use actual measured results and known limitations.

**Status:** Pending.

## Known release blockers

- Daily Kalimati price data is historical and ends on 2021-05-13. The forecast endpoint refuses to forecast from stale data; do not present these historical records as live market prices.
- The crop benchmark is not verified Nepal-specific field data.
- The price model has not yet passed a seven-day rolling-origin evaluation across all supported commodities.
- Frontend, email verification, password reset, admin model management and deployment are not implemented.
- Public production launch requires operational controls including rate limiting, account recovery, secret management, HTTPS, backups and monitoring.

## GitHub routine

- Use focused branches and PRs.
- Keep commits meaningful and reviewable.
- Invite the supervisor as collaborator.
- Do not claim a feature, dataset, metric or test is complete without evidence.
- Keep the approved scope; no mobile app, disease detection, IoT, satellite, marketplace or payment features.
