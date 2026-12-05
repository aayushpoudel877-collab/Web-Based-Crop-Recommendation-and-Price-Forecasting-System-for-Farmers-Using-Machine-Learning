"""Response schemas for historical Kalimati prices and forecasts."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


class VegetableOption(BaseModel):
    commodity: str
    grade: str
    market: str
    unit: str
    first_observed_on: date
    last_observed_on: date
    observation_count: int


class VegetableListResponse(BaseModel):
    items: list[VegetableOption]
    total: int


class PriceObservation(BaseModel):
    observed_on: date
    commodity: str
    grade: str
    market: str
    unit: str
    minimum_price: Decimal
    maximum_price: Decimal
    average_price: Decimal
    source_name: str


class PriceHistoryResponse(BaseModel):
    commodity: str
    grade: str
    market: str
    unit: str
    items: list[PriceObservation]
    total: int
    limit: int
    offset: int
    data_through_date: date | None


class ForecastPointResponse(BaseModel):
    forecast_date: date
    predicted_price_npr_per_kg: Decimal


class PriceForecastResponse(BaseModel):
    commodity: str
    grade: str
    market: str
    unit: str
    model_version: str
    model_type: str
    dataset_sha256: str
    source_names: list[str]
    forecast_as_of: date
    generated_at: datetime
    horizon_days: int
    data_is_current: bool
    warning: str | None
    items: list[ForecastPointResponse]
