"""API tests for price browsing, stale forecast protection and admin imports."""

from collections.abc import Generator
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.models import AuditLog, PriceRecord, User
from app.db.session import get_db
from app.main import app

CSV_HEADER = "commodity,date,unit,minimum_npr,maximum_npr,average_npr\n"


@pytest.fixture()
def price_api(monkeypatch) -> Generator[tuple[TestClient, Session, str, str], None, None]:
    monkeypatch.setenv("MEROKRISHI_JWT_SECRET", "test-secret-with-more-than-thirty-two-bytes")
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = session_factory()
    farmer = User(
        full_name="Price Farmer",
        email="price.farmer@example.com",
        password_hash=hash_password("secure-farmer-test-password"),
        role="farmer",
    )
    admin = User(
        full_name="Price Admin",
        email="price.admin@example.com",
        password_hash=hash_password("secure-admin-test-password"),
        role="admin",
    )
    session.add_all([farmer, admin])
    session.commit()
    session.refresh(farmer)
    session.refresh(admin)

    today = date.today()
    for index in range(35):
        average = Decimal(40) + Decimal(index) / Decimal(10)
        session.add(
            PriceRecord(
                commodity="Tomato Big(Nepali)",
                grade="",
                market="Kalimati",
                observed_on=today - timedelta(days=34 - index),
                unit="NPR/kg",
                minimum_price=average - Decimal(2),
                maximum_price=average + Decimal(2),
                average_price=average,
                source_name="test source",
            )
        )
    for index in range(30):
        observed = date(2020, 1, 1) + timedelta(days=index)
        session.add(
            PriceRecord(
                commodity="Old Onion",
                grade="",
                market="Kalimati",
                observed_on=observed,
                unit="NPR/kg",
                minimum_price=Decimal(20),
                maximum_price=Decimal(24),
                average_price=Decimal(22),
                source_name="old test source",
            )
        )
    session.commit()

    farmer_token, _ = create_access_token(farmer.id)
    admin_token, _ = create_access_token(admin.id)

    def override_get_db() -> Generator[Session, None, None]:
        yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, session, farmer_token, admin_token
    finally:
        app.dependency_overrides.clear()
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_public_price_list_and_history(price_api) -> None:
    client, _session, _farmer_token, _admin_token = price_api

    vegetables = client.get("/api/v1/prices/vegetables")
    history = client.get(
        "/api/v1/prices/Tomato%20Big%28Nepali%29/history?limit=5"
    )

    assert vegetables.status_code == 200
    assert vegetables.json()["total"] == 2
    assert history.status_code == 200
    assert history.json()["total"] == 35
    assert len(history.json()["items"]) == 5
    assert history.json()["items"][0]["average_price"] == "43.4000"
    assert history.json()["unit"] == "NPR/kg"


def test_forecast_returns_limited_baseline_points_and_persists_run(price_api) -> None:
    client, session, _farmer_token, _admin_token = price_api

    response = client.get(
        "/api/v1/prices/Tomato%20Big%28Nepali%29/forecast?horizon=3"
    )

    assert response.status_code == 200
    body = response.json()
    assert body["model_type"] == "previous_observation_baseline"
    assert body["horizon_days"] == 3
    assert len(body["items"]) == 3
    assert body["items"][0]["predicted_price_npr_per_kg"] == "43.4000"
    assert body["data_is_current"] is True
    assert session.query(PriceRecord).count() == 65


def test_forecast_refuses_stale_historical_data(price_api) -> None:
    client, _session, _farmer_token, _admin_token = price_api

    response = client.get("/api/v1/prices/Old%20Onion/forecast")

    assert response.status_code == 409
    assert "dataset is more than 30 days old" in response.json()["detail"]


def test_price_csv_upload_requires_admin_and_is_idempotent(price_api) -> None:
    client, session, farmer_token, admin_token = price_api
    content = (CSV_HEADER + "Potato,2025-01-01,Kg,30,40,35\n").encode()

    denied = client.post(
        "/api/v1/admin/prices/upload",
        headers={"Authorization": f"Bearer {farmer_token}"},
        files={"file": ("prices.csv", content, "text/csv")},
    )
    first = client.post(
        "/api/v1/admin/prices/upload",
        headers={"Authorization": f"Bearer {admin_token}"},
        files={"file": ("prices.csv", content, "text/csv")},
    )
    second = client.post(
        "/api/v1/admin/prices/upload",
        headers={"Authorization": f"Bearer {admin_token}"},
        files={"file": ("prices.csv", content, "text/csv")},
    )

    assert denied.status_code == 403
    assert first.status_code == 201
    assert first.json()["rows_inserted"] == 1
    assert second.status_code == 201
    assert second.json()["rows_inserted"] == 0
    assert second.json()["rows_unchanged"] == 1
    assert session.query(PriceRecord).filter_by(commodity="Potato").count() == 1
    assert session.query(AuditLog).filter_by(action="price_csv_import").count() == 2


def test_price_csv_upload_rejects_invalid_file_without_partial_import(price_api) -> None:
    client, session, _farmer_token, admin_token = price_api
    content = (
        CSV_HEADER
        + "Potato,2025-01-01,Kg,30,40,35\n"
        + "Tomato,not-a-date,Kg,30,40,35\n"
    ).encode()

    response = client.post(
        "/api/v1/admin/prices/upload",
        headers={"Authorization": f"Bearer {admin_token}"},
        files={"file": ("prices.csv", content, "text/csv")},
    )

    assert response.status_code == 422
    assert session.query(PriceRecord).filter_by(commodity="Potato").count() == 0
