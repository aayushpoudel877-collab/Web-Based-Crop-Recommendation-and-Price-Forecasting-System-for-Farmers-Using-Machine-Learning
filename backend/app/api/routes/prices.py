"""Public Kalimati vegetable price history and guarded forecast endpoints."""

import re
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
from typing import Annotated

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import ForecastPoint, ForecastRun, ModelVersion, PriceRecord
from app.db.session import get_db
from app.ml.price_model import (
    MIN_HISTORY,
    PreviousObservationBaselineRegressor,
    forecast_price,
)
from app.schemas.prices import (
    ForecastPointResponse,
    PriceForecastResponse,
    PriceHistoryResponse,
    PriceObservation,
    VegetableListResponse,
    VegetableOption,
)

router = APIRouter(prefix="/prices", tags=["vegetable prices"])
DatabaseSession = Annotated[Session, Depends(get_db)]
MAX_STALE_DAYS = 30

router = APIRouter(prefix="/prices", tags=["vegetable prices"])
DatabaseSession = Annotated[Session, Depends(get_db)]
MAX_STALE_DAYS = 30


@router.get("/vegetables", response_model=VegetableListResponse)
def list_vegetables(
    db: DatabaseSession,
    market: Annotated[str, Query(min_length=1, max_length=120)] = "Kalimati",
) -> VegetableListResponse:
    """List commodity/grade combinations actually present in the database."""
    rows = db.execute(
        select(
            PriceRecord.commodity,
            PriceRecord.grade,
            PriceRecord.market,
            PriceRecord.unit,
            func.min(PriceRecord.observed_on).label("first_observed_on"),
            func.max(PriceRecord.observed_on).label("last_observed_on"),
            func.count(PriceRecord.id).label("observation_count"),
        )
        .where(PriceRecord.market == market)
        .group_by(
            PriceRecord.commodity,
            PriceRecord.grade,
            PriceRecord.market,
            PriceRecord.unit,
        )
        .order_by(PriceRecord.commodity, PriceRecord.grade)
    ).all()
    return VegetableListResponse(
        items=[
            VegetableOption(
                commodity=row.commodity,
                grade=row.grade,
                market=row.market,
                unit=row.unit,
                first_observed_on=row.first_observed_on,
                last_observed_on=row.last_observed_on,
                observation_count=row.observation_count,
            )
            for row in rows
        ],
        total=len(rows),
    )


@router.get("/{commodity}/history", response_model=PriceHistoryResponse)
def get_price_history(
    commodity: str,
    db: DatabaseSession,
    grade: Annotated[str, Query(max_length=80)] = "",
    market: Annotated[str, Query(min_length=1, max_length=120)] = "Kalimati",
    start_date: date | None = None,
    end_date: date | None = None,
    limit: Annotated[int, Query(ge=1, le=365)] = 90,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PriceHistoryResponse:
    """Return observed prices only; never interpolate or fabricate missing dates."""
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date must not be after end_date")
    filters = [
        PriceRecord.commodity == commodity,
        PriceRecord.grade == grade,
        PriceRecord.market == market,
    ]
    if start_date:
        filters.append(PriceRecord.observed_on >= start_date)
    if end_date:
        filters.append(PriceRecord.observed_on <= end_date)

    total = db.scalar(select(func.count(PriceRecord.id)).where(*filters)) or 0
    records = db.scalars(
        select(PriceRecord)
        .where(*filters)
        .order_by(PriceRecord.observed_on.desc(), PriceRecord.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    latest = db.scalar(
        select(func.max(PriceRecord.observed_on)).where(
            PriceRecord.commodity == commodity,
            PriceRecord.grade == grade,
            PriceRecord.market == market,
        )
    )
    if total == 0:
        raise HTTPException(
            status_code=404,
            detail="No price observations found for this commodity and grade",
        )

    return PriceHistoryResponse(
        commodity=commodity,
        grade=grade,
        market=market,
        unit="NPR/kg",
        items=[
            PriceObservation(
                observed_on=item.observed_on,
                commodity=item.commodity,
                grade=item.grade,
                market=item.market,
                unit=item.unit,
                minimum_price=item.minimum_price,
                maximum_price=item.maximum_price,
                average_price=item.average_price,
                source_name=item.source_name,
            )
            for item in records
        ],
        total=total,
        limit=limit,
        offset=offset,
        data_through_date=latest,
    )


@router.get("/{commodity}/forecast", response_model=PriceForecastResponse)
def forecast_vegetable_price(
    commodity: str,
    db: DatabaseSession,
    grade: Annotated[str, Query(max_length=80)] = "",
    market: Annotated[str, Query(min_length=1, max_length=120)] = "Kalimati",
    horizon: Annotated[int, Query(ge=1, le=7)] = 7,
) -> PriceForecastResponse:
    """Generate a recursive persistence-baseline forecast only from recent enough data."""
    records = db.scalars(
        select(PriceRecord)
        .where(
            PriceRecord.commodity == commodity,
            PriceRecord.grade == grade,
            PriceRecord.market == market,
        )
        .order_by(PriceRecord.observed_on)
    ).all()
    if len(records) < MIN_HISTORY:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"At least {MIN_HISTORY} valid observations are required for forecasting",
        )
    data_through = records[-1].observed_on
    today = date.today()
    if data_through < today - timedelta(days=MAX_STALE_DAYS):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Latest observation is {data_through.isoformat()}. "
                "Forecasting is disabled because this dataset is more than "
                f"{MAX_STALE_DAYS} days old. Import a recent, verified market dataset first."
            ),
        )

    series = pd.DataFrame(
        [
            {"date": item.observed_on, "price_npr_per_kg": float(item.average_price)}
            for item in records
        ]
    )
    try:
        predictions = forecast_price(
            PreviousObservationBaselineRegressor(),
            series,
            horizon=horizon,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    digest_input = "\n".join(
        "|".join(
            (
                item.commodity,
                item.grade,
                item.market,
                item.observed_on.isoformat(),
                item.unit,
                str(item.minimum_price),
                str(item.maximum_price),
                str(item.average_price),
                item.source_name,
                item.source_url or "",
            )
        )
        for item in records
    )
    dataset_hash = sha256(digest_input.encode("utf-8")).hexdigest()
    slug = re.sub(r"[^a-z0-9]+", "-", commodity.lower()).strip("-")[:36] or "commodity"
    model_version_name = f"price-baseline-{slug}-{dataset_hash[:12]}"
    model_version = db.scalar(
        select(ModelVersion).where(
            ModelVersion.model_type == "price",
            ModelVersion.version == model_version_name,
        )
    )
    if model_version is None:
        model_version = ModelVersion(
            model_type="price",
            version=model_version_name,
            artifact_path="builtin:previous-observation-baseline",
            dataset_hash=dataset_hash,
            metrics={
                "selected_model": "previous_observation_baseline",
                "selection_reason": "Current validated serving baseline; not a fitted ML model.",
                "forecast_method": "recursive persistence baseline",
            },
            status="active",
        )
        db.add(model_version)
        db.flush()

    run = ForecastRun(
        commodity=commodity,
        market=market,
        model_version_id=model_version.id,
        data_through_date=data_through,
        horizon_days=horizon,
    )
    db.add(run)
    db.flush()
    points = [
        ForecastPoint(
            forecast_run_id=run.id,
            forecast_date=date.fromisoformat(item["date"]),
            predicted_price=Decimal(str(item["predicted_price_npr_per_kg"])).quantize(
                Decimal("0.0001")
            ),
        )
        for item in predictions
    ]
    db.add_all(points)
    db.commit()
    db.refresh(run)

    return PriceForecastResponse(
        commodity=commodity,
        grade=grade,
        market=market,
        unit="NPR/kg",
        model_version=model_version_name,
        model_type="previous_observation_baseline",
        dataset_sha256=dataset_hash,
        source_names=sorted({item.source_name for item in records}),
        forecast_as_of=data_through,
        generated_at=run.forecast_generated_at,
        horizon_days=horizon,
        data_is_current=True,
        warning=(
            "Baseline estimate, not a guarantee. It assumes the latest observed price "
            "persists; market conditions may change."
        ),
        items=[
            ForecastPointResponse(
                forecast_date=date.fromisoformat(item["date"]),
                predicted_price_npr_per_kg=Decimal(
                    str(item["predicted_price_npr_per_kg"])
                ).quantize(Decimal("0.0001")),
            )
            for item in predictions
        ],
    )
