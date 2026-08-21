from fastapi import APIRouter, HTTPException
from backend.app.persistence.database import store


router = APIRouter(prefix="/api/listings", tags=["listings"])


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
