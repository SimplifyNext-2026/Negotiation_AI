"""Channel-independent interpretation of rent, lease and move-in proposals."""
import re
from backend.app.negotiation.models import Offer


def interpret_offer(text: str) -> Offer:
    amounts = re.findall(r"\$([0-9][0-9,]*)", text)
    lease = re.search(r"(\d+)(?:-month lease|\s+(?:months?|mths?)(?:\s+lease)?)", text, re.I)
    move_in = re.search(r"move[ -]in(?: on)? (\d{4}-\d{2}-\d{2}|[A-Za-z]+ \d{1,2})", text, re.I)
    return Offer(rent=int(amounts[-1].replace(',', '')) if amounts else None,
        lease_months=int(lease[1]) if lease else None,
        move_in=move_in[1] if move_in else None,
        agreed=bool(re.search(r"\byes\b.*\bconsider\b|owner is open to|owner is agreeable to|\bOK at\b|works for the owner", text, re.I)),
        rejected=bool(re.search(r"refuses further|offer is rejected|no further negotiation|declined the offer", text, re.I)))
