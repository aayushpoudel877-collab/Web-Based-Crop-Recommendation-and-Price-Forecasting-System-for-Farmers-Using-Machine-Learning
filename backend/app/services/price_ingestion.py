"""Strict CSV validation and transactional ingestion for Kalimati price observations."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import AuditLog, PriceRecord

REQUIRED_COLUMNS = {
    "commodity",
    "date",
    "unit",
    "minimum_npr",
    "maximum_npr",
    "average_npr",
}
OPTIONAL_COLUMNS = {"grade", "source_record_id"}
MAX_IMPORT_ROWS = 50_000


class PriceImportError(ValueError):
    """Raised when an uploaded market-price CSV is not safe to import."""


@dataclass(frozen=True)
class PriceImportResult:
    """Summary of one committed CSV import."""

    source_sha256: str
    rows_seen: int
    rows_inserted: int
    rows_unchanged: int
    source_name: str


def _decimal(value: str, field: str, row_number: int) -> Decimal:
    try:
        number = Decimal(value.strip())
    except (InvalidOperation, AttributeError):
        raise PriceImportError(f"Row {row_number}: {field} must be a valid decimal") from None
    if not number.is_finite() or number < 0:
        raise PriceImportError(f"Row {row_number}: {field} must be finite and non-negative")
    if number >= Decimal(100000000) or number.as_tuple().exponent < -4:
        raise PriceImportError(
            f"Row {row_number}: {field} exceeds the supported precision "
            "of 8 integer and 4 decimal places"
        )
    return number


def parse_price_csv(
    content: bytes,
    *,
    source_name: str,
    source_url: str | None = None,
) -> tuple[list[dict], str]:
    """Parse a normalized CSV without silently coercing malformed rows."""
    if not content:
        raise PriceImportError("The uploaded CSV is empty")
    if len(content) > 10 * 1024 * 1024:
        raise PriceImportError("CSV files must be 10 MiB or smaller")
    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise PriceImportError("CSV must use UTF-8 encoding") from None

    reader = csv.DictReader(io.StringIO(decoded, newline=""))
    if reader.fieldnames is None:
        raise PriceImportError("CSV header row is missing")
    headers = [header.strip() for header in reader.fieldnames if header]
    if len(headers) != len(set(headers)):
        raise PriceImportError("CSV contains duplicate column names")
    header_set = set(headers)
    if not REQUIRED_COLUMNS.issubset(header_set):
        missing = sorted(REQUIRED_COLUMNS - header_set)
        raise PriceImportError(f"CSV is missing required columns: {', '.join(missing)}")
    unexpected = header_set - REQUIRED_COLUMNS - OPTIONAL_COLUMNS
    if unexpected:
        raise PriceImportError(f"CSV contains unsupported columns: {', '.join(sorted(unexpected))}")

    records: list[dict] = []
    seen: set[tuple[str, str, date]] = set()
    for row_number, raw in enumerate(reader, start=2):
        if row_number > MAX_IMPORT_ROWS + 1:
            raise PriceImportError(f"CSV exceeds the {MAX_IMPORT_ROWS} row limit")
        if None in raw:
            raise PriceImportError(f"Row {row_number}: more values than the header")
        row = {str(key).strip(): (value or "").strip() for key, value in raw.items() if key}
        commodity = row.get("commodity", "").strip()
        grade = row.get("grade", "").strip()
        if not commodity or len(commodity) > 120:
            raise PriceImportError(f"Row {row_number}: commodity is required and must be at most 120 characters")
        if len(grade) > 80:
            raise PriceImportError(f"Row {row_number}: grade must be at most 80 characters")
        unit = row.get("unit", "").strip().lower().replace(" ", "")
        if unit not in {"kg", "kilogram", "kilograms"}:
            raise PriceImportError(
                f"Row {row_number}: unsupported unit {row.get('unit')!r}; only per-kilogram data is accepted"
            )
        date_value = row.get("date", "")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_value):
            raise PriceImportError(f"Row {row_number}: date must use YYYY-MM-DD")
        try:
            observed_on = date.fromisoformat(date_value)
        except ValueError:
            raise PriceImportError(f"Row {row_number}: date must be a valid calendar date") from None
        minimum = _decimal(row.get("minimum_npr", ""), "minimum_npr", row_number)
        maximum = _decimal(row.get("maximum_npr", ""), "maximum_npr", row_number)
        average = _decimal(row.get("average_npr", ""), "average_npr", row_number)
        if minimum > maximum or not minimum <= average <= maximum:
            raise PriceImportError(
                f"Row {row_number}: prices must satisfy minimum_npr <= average_npr <= maximum_npr"
            )
        if observed_on > date.today():
            raise PriceImportError(f"Row {row_number}: future market dates are not allowed")
        key = (commodity, grade, observed_on)
        if key in seen:
            raise PriceImportError(f"Row {row_number}: duplicate commodity/grade/date in uploaded CSV")
        seen.add(key)
        source_record_id = row.get("source_record_id") or hashlib.sha256(
            f"{commodity}|{grade}|{observed_on.isoformat()}".encode()
        ).hexdigest()
        records.append(
            {
                "commodity": commodity,
                "grade": grade,
                "market": "Kalimati",
                "observed_on": observed_on,
                "unit": "NPR/kg",
                "minimum_price": minimum,
                "maximum_price": maximum,
                "average_price": average,
                "source_name": source_name[:160],
                "source_url": source_url,
                "source_record_id": source_record_id[:255],
            }
        )
    if not records:
        raise PriceImportError("CSV contains a header but no data rows")
    return records, hashlib.sha256(content).hexdigest()


def import_price_csv(
    db: Session,
    content: bytes,
    *,
    source_name: str,
    source_url: str | None = None,
    actor_user_id: int | None = None,
) -> PriceImportResult:
    """Validate the complete file, then insert it in one transaction.

    Existing identical observations are skipped. A conflicting observation aborts
    the entire import rather than overwriting historical source data.
    """
    records, digest = parse_price_csv(content, source_name=source_name, source_url=source_url)
    commodities = {item["commodity"] for item in records}
    dates = [item["observed_on"] for item in records]
    existing_rows = db.scalars(
        select(PriceRecord).where(
            PriceRecord.market == "Kalimati",
            PriceRecord.commodity.in_(commodities),
            PriceRecord.observed_on.between(min(dates), max(dates)),
        )
    ).all()
    existing = {
        (item.commodity, item.grade, item.observed_on): item
        for item in existing_rows
    }

    inserts: list[PriceRecord] = []
    unchanged = 0
    for item in records:
        key = (item["commodity"], item["grade"], item["observed_on"])
        previous = existing.get(key)
        if previous is None:
            inserts.append(PriceRecord(**item))
            continue
        same_values = (
            previous.minimum_price == item["minimum_price"]
            and previous.maximum_price == item["maximum_price"]
            and previous.average_price == item["average_price"]
            and previous.unit == item["unit"]
        )
        if not same_values:
            raise PriceImportError(
                "Import conflicts with an existing observation for "
                f"{item['commodity']} ({item['grade'] or 'unspecified grade'}) "
                f"on {item['observed_on'].isoformat()}; no rows were imported"
            )
        unchanged += 1

    try:
        db.add_all(inserts)
        db.flush()
        if actor_user_id is not None:
            db.add(
                AuditLog(
                    user_id=actor_user_id,
                    action="price_csv_import",
                    resource_type="price_records",
                    resource_id=digest[:16],
                    details={
                        "source_name": source_name[:160],
                        "source_sha256": digest,
                        "rows_seen": len(records),
                        "rows_inserted": len(inserts),
                        "rows_unchanged": unchanged,
                    },
                )
            )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise PriceImportError(
            "Import conflicts with a concurrent or existing database observation; "
            "no rows were committed"
        ) from exc
    except Exception:
        db.rollback()
        raise
    return PriceImportResult(
        source_sha256=digest,
        rows_seen=len(records),
        rows_inserted=len(inserts),
        rows_unchanged=unchanged,
        source_name=source_name[:160],
    )
