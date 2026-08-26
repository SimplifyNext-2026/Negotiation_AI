from backend.app.adapters.property.base import SearchPropertySourceAdapter
from backend.app.domain.listing import PropertySearchResult
from backend.app.domain.policy import UserPolicy
from backend.app.property.filter import filter_search_listings
from backend.app.property.normalizer import SearchListingNormalizer
from backend.app.property.ranker import SearchListingRanker


class PropertySearchService:
    def __init__(
        self,
        adapter: SearchPropertySourceAdapter,
        normalizer: SearchListingNormalizer | None = None,
        ranker: SearchListingRanker | None = None,
    ):
        self._adapter = adapter
        self._normalizer = normalizer or SearchListingNormalizer()
        self._ranker = ranker or SearchListingRanker()

    def search_properties(
        self, policy: UserPolicy, limit: int = 5
    ) -> PropertySearchResult:
        if limit < 1:
            raise ValueError("limit must be at least 1")

        source_listings = self._adapter.search(policy)
        normalized = [self._normalizer.normalize(item) for item in source_listings]
        qualified = filter_search_listings(normalized, policy)
        shortlisted = self._ranker.rank(qualified, policy)[:limit]
        return PropertySearchResult(
            total_found=len(normalized),
            qualified_count=len(qualified),
            shortlisted_count=len(shortlisted),
            listings=shortlisted,
        )
