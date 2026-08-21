from pathlib import Path
from fastapi import APIRouter
from pydantic import BaseModel
from backend.app.config import settings
from backend.app.orchestrator import import_listings


router = APIRouter(prefix="/api/imports", tags=["imports"])


class ImportRequest(BaseModel):
    file_name: str = "approved_listings.csv"
    source_type: str = "COMPANY_APPROVED_CSV"
    permission_reference: str


@router.post("/listings")
def import_listing_csv(request: ImportRequest):
    path: Path = settings.data_dir / request.file_name
    return import_listings(path, request.permission_reference)
