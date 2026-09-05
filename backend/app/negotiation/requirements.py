"""Extract explicit negotiation instructions alongside the existing search parser."""
import re
from backend.app.domain.negotiation import NegotiationAuthority
from backend.app.negotiation.models import NegotiationTerms


OFFER_PATTERN = r"(?:start negotiating from|start from|starting (?:at|from)|offer)\s*(?:S?\$)?([\d,]+)"


def has_explicit_offer(text: str) -> bool:
    return bool(re.search(OFFER_PATTERN, text, re.I))


def parse_negotiation_terms(text: str, max_rent: int, *, lease_months: int | None = None, move_in: str | None = None) -> NegotiationTerms:
    start = re.search(OFFER_PATTERN, text, re.I)
    date = re.search(r'\b(Sep(?:tember)? \d{1,2})\b', text, re.I)
    if date:
        move_in = re.sub(r'^September', 'Sep', date[1], flags=re.I).title()
    lease_change_allowed = bool(re.search(r'\b(?:allow|may change) lease duration\b', text, re.I))
    if re.search(r'ask.*(?:lease|duration)|before changing.*lease', text, re.I):
        lease_change_allowed = False
    return NegotiationTerms(max_rent=max_rent,
        initial_rent=int(start[1].replace(',', '')) if start else max_rent,
        lease_months=lease_months or 12, move_in=move_in,
        authority=NegotiationAuthority(rent=bool(re.search(r'negotiat|\boffer\b', text, re.I)),
            lease_term=lease_change_allowed))
