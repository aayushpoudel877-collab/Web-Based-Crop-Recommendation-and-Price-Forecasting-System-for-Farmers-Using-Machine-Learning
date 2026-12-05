# Changelog

## Unreleased

- Add administrator-only Kalimati CSV ingestion with strict schema, unit/date/decimal validation, source checksums, idempotent imports, conflict rejection and audit logging.
- Add database-backed vegetable/grade discovery and paginated historical price APIs.
- Add persisted recursive price forecast runs and points using the currently selected previous-observation baseline.
- Refuse price forecasts when the latest observation is more than 30 days old; committed Kalimati daily history ends in 2021 and must not be represented as current.
- Add tests for malformed uploads, duplicate/conflicting records, role enforcement, price history and stale forecast protection.
- Add an exact normalized CSV upload contract and update API/roadmap documentation.
- Add an authenticated, owner-scoped and paginated crop recommendation history endpoint.
- Add isolated API tests for authentication, farmer data isolation, newest-first ordering and pagination.
- Reject NaN and infinite crop recommendation inputs.
- Select the price forecasting serving model using validation-only comparison with a persistence baseline; use the baseline when the Random Forest does not beat it.
- Record per-feature training-domain ranges in the crop model manifest and reject requests outside those observed ranges.
- Extend CI to train all supported Kalimati price models and publish their evaluation metrics.
- Correct API, architecture, roadmap, crop recommendation and phase-review documentation to distinguish implemented features from planned work.
- Configure an explicit Alembic path separator to remove legacy configuration ambiguity.

## Earlier implementation milestones

- Add PostgreSQL schema, Alembic migrations and database readiness checks.
- Add farmer registration/login, Argon2 password hashing, signed access tokens and role-based authorization.
- Add authenticated crop recommendation API, persistence, model provenance and artifact integrity checks.
- Add historical Kalimati data preparation, validation and source provenance.
