"""Administrator-only market-price data ingestion endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.models import User
from app.db.session import get_db
from app.services.price_ingestion import PriceImportError, import_price_csv

router = APIRouter(prefix="/admin", tags=["administration"])
DatabaseSession = Annotated[Session, Depends(get_db)]
Administrator = Annotated[User, Depends(require_roles("admin"))]


@router.get("/access-check", dependencies=[Depends(require_roles("admin"))])
def administrator_access_check() -> dict[str, str]:
    """Return success only to authenticated administrator accounts."""
    return {"status": "ok", "access": "admin"}


@router.post("/prices/upload", status_code=status.HTTP_201_CREATED)
async def upload_price_csv(
    user: Administrator,
    db: DatabaseSession,
    file: Annotated[UploadFile, File(description="Normalized Kalimati price CSV")],
    source_name: Annotated[str, Form(min_length=2, max_length=160)] = "Kalimati historical CSV",
    source_url: Annotated[str | None, Form(max_length=2000)] = None,
) -> dict[str, object]:
    """Validate a whole CSV before importing any rows; conflicting records abort."""
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=422, detail="Upload a .csv file")
    if source_url and not source_url.startswith(("https://", "http://")):
        raise HTTPException(status_code=422, detail="source_url must use HTTP or HTTPS")
    content = await file.read(10 * 1024 * 1024 + 1)
    await file.close()
    try:
        result = import_price_csv(
            db,
            content,
            source_name=source_name,
            source_url=source_url,
            actor_user_id=user.id,
        )
    except PriceImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return {
        "status": "imported",
        "source_sha256": result.source_sha256,
        "rows_seen": result.rows_seen,
        "rows_inserted": result.rows_inserted,
        "rows_unchanged": result.rows_unchanged,
        "message": "No existing observation was overwritten.",
    }
