from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.app.api.dependencies import get_search_service
from backend.app.domain.listing import PropertySearchResult
from backend.app.domain.policy import UserPolicy
from backend.app.persistence.database import store


router = APIRouter(prefix="/api/listings", tags=["listings"])


class SearchListingsRequest(BaseModel):
    policy: UserPolicy
    limit: int = Field(default=5, ge=1, le=100)


@router.post("/search", response_model=PropertySearchResult)
async def search_listings(request: SearchListingsRequest) -> PropertySearchResult:
    return get_search_service().search_properties(request.policy, request.limit)


@router.get("")
def get_listings(session_id: str | None = None):
    return list(store.listings.values())


@router.get("/{listing_id}")
def get_listing(listing_id: str):
    listing = store.listings.get(listing_id)
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")
    return listing


@router.get("/{listing_id}/facts")
def get_listing_facts(listing_id: str):
    return store.facts.get(listing_id, [])
