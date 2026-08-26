import json
from pathlib import Path
from typing import Any

from backend.app.adapters.property.base import SearchPropertySourceAdapter
from backend.app.domain.listing import SearchListing
from backend.app.domain.policy import UserPolicy
from backend.app.property.normalizer import SearchListingNormalizer


class MockPropertyAdapter(SearchPropertySourceAdapter):
    def __init__(
        self,
        fixture_path: Path | None = None,
        normalizer: SearchListingNormalizer | None = None,
    ):
        default_fixture = Path(__file__).resolve().parents[3] / "data" / "listings.json"
        self._fixture_path = fixture_path or default_fixture
        self._normalizer = normalizer or SearchListingNormalizer()

    def search(self, policy: UserPolicy) -> list[SearchListing]:
        del policy
        try:
            with self._fixture_path.open(encoding="utf-8") as fixture:
                raw_listings: list[dict[str, Any]] = json.load(fixture)
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(
                f"Could not load mock listings from {self._fixture_path}: {exc}"
            ) from exc
        return [self._normalizer.normalize(raw) for raw in raw_listings]
