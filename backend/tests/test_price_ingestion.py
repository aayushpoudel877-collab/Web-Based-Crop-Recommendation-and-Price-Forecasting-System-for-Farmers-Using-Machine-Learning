"""Validation and transactional behavior for Kalimati CSV ingestion."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import PriceRecord
from app.services.price_ingestion import (
    PriceImportError,
    import_price_csv,
    parse_price_csv,
)

HEADER = "commodity,date,unit,minimum_npr,maximum_npr,average_npr\n"


def test_parse_normalized_csv_and_calculate_source_hash() -> None:
    content = (HEADER + "Tomato Big(Nepali),2024-01-01,Kg,10,20,15\n").encode()
    rows, digest = parse_price_csv(content, source_name="test source")

    assert len(digest) == 64
    assert rows[0]["commodity"] == "Tomato Big(Nepali)"
    assert rows[0]["unit"] == "NPR/kg"
    assert rows[0]["average_price"] == Decimal(15)


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("Tomato,not-a-date,Kg,10,20,15\n", "date must use YYYY-MM-DD"),
        ("Tomato,2024-01-01,Dozen,10,20,15\n", "only per-kilogram data"),
        ("Tomato,2024-01-01,Kg,20,10,15\n", "minimum_npr <= average_npr"),
        ("Tomato,2024-01-01,Kg,-1,10,5\n", "non-negative"),
        ("Tomato,2024-01-01,Kg,10,20,NaN\n", "finite and non-negative"),
    ],
)
def test_invalid_rows_are_rejected(row: str, message: str) -> None:
    with pytest.raises(PriceImportError, match=message):
        parse_price_csv((HEADER + row).encode(), source_name="test source")


def test_duplicate_dates_inside_upload_are_rejected() -> None:
    content = (
        HEADER
        + "Tomato,2024-01-01,Kg,10,20,15\n"
        + "Tomato,2024-01-01,Kg,11,21,16\n"
    ).encode()
    with pytest.raises(PriceImportError, match="duplicate commodity/grade/date"):
        parse_price_csv(content, source_name="test source")


def test_import_is_idempotent_and_never_overwrites_existing_observations() -> None:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    content = (HEADER + "Tomato,2024-01-01,Kg,10,20,15\n").encode()
    try:
        with Session(engine) as db:
            first = import_price_csv(db, content, source_name="verified source")
            second = import_price_csv(db, content, source_name="verified source")
            records = db.scalars(select(PriceRecord)).all()

            assert first.rows_inserted == 1
            assert first.rows_unchanged == 0
            assert second.rows_inserted == 0
            assert second.rows_unchanged == 1
            assert len(records) == 1
            assert records[0].observed_on == date(2024, 1, 1)

            conflicting = (
                HEADER + "Tomato,2024-01-01,Kg,11,21,16\n"
            ).encode()
            with pytest.raises(PriceImportError, match="conflicts with an existing observation"):
                import_price_csv(db, conflicting, source_name="different source")
            db.expire_all()
            saved = db.scalars(select(PriceRecord)).all()
            assert len(saved) == 1
            assert saved[0].average_price == Decimal("15.0000")
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()
