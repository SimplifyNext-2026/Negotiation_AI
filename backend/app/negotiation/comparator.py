def rank_deals(deals: list[dict]) -> list[dict]:
    """Rank confirmed, non-binding opportunities by rent, then MRT walk time."""
    return [dict(deal, rank=rank) for rank, deal in enumerate(sorted(deals,
        key=lambda d: (d['rent'], d.get('mrt_minutes') if d.get('mrt_minutes') is not None else 999, d['listing_id'])), 1)]
