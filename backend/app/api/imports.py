from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field

from backend.app.config import settings
from backend.app.domain.validation import RowValidationError
from backend.app.orchestrator import (
    import_listings,
    reset_demo_state,
    seed_listings_if_needed,
)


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


class DemoResetRequest(BaseModel):
    apply_demo_replies: bool = False


class DemoRepliesSummary(BaseModel):
    applied_count: int = Field(ge=0)
    applied: list[str]
    skipped: list[str]
    updated_listings: list[str]
    follow_up_required: list[str]


class DemoResetResponse(BaseModel):
    demo_only: Literal[True]
    import_summary: ImportSummary
    demo_replies: DemoRepliesSummary | None


def _run_import(path: Path, permission_reference: str) -> ImportSummary:
    return _summarize(import_listings, path, permission_reference)


def _run_seed(path: Path, permission_reference: str) -> ImportSummary:
    return _summarize(seed_listings_if_needed, path, permission_reference)


def _summarize(run, path: Path, permission_reference: str) -> ImportSummary:
    try:
        summary = ImportSummary.model_validate(
            run(path, permission_reference)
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
    """Load the company-approved demo CSV once; later calls describe that import.

    The frontend calls this on every page load, so it must not rewrite state that
    a restart just restored. Use /api/imports/demo-reset to reseed deliberately.
    """

    path = settings.data_dir / settings.default_csv
    return _run_seed(path, "company-approval-seed")


@router.post("/demo-reset", response_model=DemoResetResponse)
def reset_demo(request: DemoResetRequest) -> DemoResetResponse:
    """Destructively restore the local demo database to its seed state."""

    if settings.messaging_mode.casefold() != "simulator":
        raise HTTPException(
            status_code=403,
            detail="Demo reset is only available in simulator mode",
        )

    try:
        return DemoResetResponse.model_validate(
            reset_demo_state(include_demo_replies=request.apply_demo_replies)
        )
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=500,
            detail="Demo seed data was not found on the backend",
        ) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail="Demo seed data could not be read",
        ) from exc
