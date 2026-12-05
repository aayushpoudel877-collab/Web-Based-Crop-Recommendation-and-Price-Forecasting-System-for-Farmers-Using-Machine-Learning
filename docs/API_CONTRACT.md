# API contract and implementation status

The API base path is `/api/v1`. Implemented and planned routes are listed separately. JSON responses use ISO 8601 dates. Price values are NPR per kilogram only after the uploaded source unit has been validated.

## Implemented routes

| Method | Full path | Access | Status |
|---|---|---|---|
| GET | `/api/v1/health` | Public | Liveness check |
| GET | `/api/v1/health/ready` | Public | Database readiness check |
| POST | `/api/v1/auth/register` | Public | Farmer registration |
| POST | `/api/v1/auth/login` | Public | Bearer-token login |
| GET | `/api/v1/auth/me` | Authenticated | Safe profile |
| GET | `/api/v1/admin/access-check` | Admin | Authorization check |
| POST | `/api/v1/admin/prices/upload` | Admin | Validated, transactional CSV import |
| POST | `/api/v1/crop/recommendations` | Authenticated | Persisted crop recommendation |
| GET | `/api/v1/history/recommendations` | Authenticated | Owner-scoped, paginated crop history |
| GET | `/api/v1/prices/vegetables` | Public | Database-backed commodity/grade list |
| GET | `/api/v1/prices/{commodity}/history` | Public | Observed price history |
| GET | `/api/v1/prices/{commodity}/forecast` | Public | Guarded forecast, maximum seven days |

## Planned routes

| Method | Full path | Access | Requirement |
|---|---|---|---|
| POST | `/api/v1/auth/logout` | Authenticated | Token revocation |
| POST | `/api/v1/admin/models/retrain` | Admin | FR9 |
| GET | `/api/v1/admin/models/evaluations` | Admin | FR9 |
| POST | `/api/v1/admin/models/{model_id}/activate` | Admin | Controlled model promotion |

FR10 is optional: location-based weather fetching may be added only if a suitable provider, API terms, availability and location consent are confirmed. Crop recommendations must continue to accept manual weather inputs.

## Recommendation history

`GET /api/v1/history/recommendations` requires an `Authorization: Bearer <token>` header. It returns only records owned by the authenticated account, newest first. Query parameters are `limit` (1–100, default 20) and `offset` (0 or greater, default 0). Each item includes the original soil/weather input, ranked crop labels and uncalibrated model scores, model version, dataset SHA-256 when available, and creation timestamp.

## Crop recommendation request

`POST /api/v1/crop/recommendations` requires an authenticated farmer.

```json
{
  "nitrogen": 90,
  "phosphorus": 42,
  "potassium": 43,
  "temperature": 25.5,
  "humidity": 80,
  "ph": 6.5,
  "rainfall": 200
}
```

All seven fields are required. Unknown fields, out-of-range values, NaN and infinity are rejected with HTTP 422. Numeric ranges are API input guards, not agronomic recommendations. N/P/K use the same scale as the source benchmark; confirm units with the soil-testing method before using field measurements.

The crop response includes the saved record ID, input measurements, up to three ranked crop labels, uncalibrated model scores, model version, dataset SHA-256 and creation timestamp. Scores are not calibrated probabilities of crop success, yield estimates or guarantees. The benchmark is not verified Nepal-specific farm-level data.

## Price data import

`POST /api/v1/admin/prices/upload` is restricted to administrators and accepts multipart form data:

- `file`: UTF-8 CSV, maximum 10 MiB and 50,000 rows.
- `source_name`: required source label (2–160 characters).
- `source_url`: optional HTTP(S) source URL.

Required CSV columns are exactly: `commodity,date,unit,minimum_npr,maximum_npr,average_npr`. Optional columns are `grade,source_record_id`. Dates must be `YYYY-MM-DD`; unit must be kg/kilogram/kilograms; all prices must be finite, non-negative decimals satisfying minimum ≤ average ≤ maximum. The importer stores normalized unit `NPR/kg`.

The complete file is validated before insertion. A malformed row or a conflict with an existing observation rejects the complete import. An identical existing observation is skipped and never overwritten. Each successful import records a SHA-256 checksum and administrator audit event. CSV upload does not establish that source data is recent or accurate; source provenance must be reviewed.

## Price history

`GET /api/v1/prices/vegetables` returns only commodity/grade combinations present in the database.

`GET /api/v1/prices/{commodity}/history` supports `grade`, `market`, `start_date`, `end_date`, `limit` (1–365) and `offset`. Results contain observed minimum, maximum and average prices, source name and data-through date. Missing market dates are not interpolated.

## Price forecast

`GET /api/v1/prices/{commodity}/forecast` supports `grade`, `market` and `horizon` (1–7). At least 30 valid observations are required. The current production serving method is explicitly the previous-observation persistence baseline, not the Random Forest. It assumes the latest observed price persists and is not a guarantee or a market recommendation.

Forecasting is refused with HTTP 409 if the latest observation is more than 30 days old. This guard is essential because the committed Kalimati dataset ends on 2021-05-13. Import a recent, verified dataset before forecasts can be generated. Forecast runs and points are persisted with model/data provenance. The current one-step backtest does not establish seven-day predictive accuracy; rolling-origin evaluation remains required before claiming validated seven-day performance.

## Common errors

- HTTP 401: missing or invalid authentication.
- HTTP 403: authenticated account lacks the required role.
- HTTP 404: requested commodity/grade has no observations.
- HTTP 409: uploaded data conflicts with an existing observation, or forecast source data is stale.
- HTTP 422: invalid request, malformed CSV, unsupported units or insufficient forecast history.
- HTTP 503: unavailable database or model service.

Never expose stack traces, secrets, password hashes or filesystem paths to clients.
