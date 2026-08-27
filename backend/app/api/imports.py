from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field

from backend.app.config import settings
from backend.app.domain.validation import RowValidationError
from backend.app.orchestrator import import_listings


router = APIRouter(prefix="/api/imports", tags=["imports"])


class ImportRequest(BaseModel):
    file_name: str = "approved_listings.csv"
    source_type: str = "COMPANY_APPROVED_CSV"
    permission_reference: str


class ImportSummary(BaseModel):
    status: Literal["ready", "partial"]
    import_id: str
    row_count: int = Field(ge=0)
    valid_row_count: int = Field(ge=0)
    invalid_row_count: int = Field(ge=0)
    listing_count: int = Field(ge=0)
    contact_count: int = Field(ge=0)
    consent_count: int = Field(ge=0)
    consents_attached: bool
    validation_errors: list[RowValidationError]


def _run_import(path: Path, permission_reference: str) -> ImportSummary:
    try:
        summary = ImportSummary.model_validate(
            import_listings(path, permission_reference)
        )
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=500,
            detail="Approved listing CSV was not found on the backend",
        ) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail="Approved listing CSV could not be read",
        ) from exc

    if summary.listing_count == 0:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Approved listing CSV contained no valid listings",
                "validation_errors": jsonable_encoder(summary.validation_errors),
            },
        )
    return summary


@router.post("/listings", response_model=ImportSummary)
def import_listing_csv(request: ImportRequest) -> ImportSummary:
    path: Path = settings.data_dir / request.file_name
    return _run_import(path, request.permission_reference)


@router.post("/seed", response_model=ImportSummary)
def import_seed_listings() -> ImportSummary:
    """Idempotently load the company-approved demo CSV from its fixed path."""

    path = settings.data_dir / settings.default_csv
    return _run_import(path, "company-approval-seed")
