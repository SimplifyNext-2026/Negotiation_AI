"""Conservative, offline interpretation of broker offers.

Only an unambiguous monthly rent may drive a counter or a deal. Unknown wording
is a clarification request, not a reason to guess from the last number.
"""
import re
from datetime import date
from decimal import Decimal

from backend.app.negotiation.models import Offer

MONEY = re.compile(
    r"(?<![\w$])(?:SGD\s*\$?|S\$|\$)\s*"
    r"(?P<amount>\d+(?:,\d{3})*(?:\.\d+)?)(?P<scale>k)?(?![\w,.]\d)", re.I
)
LABEL = re.compile(
    r"\b(?P<rent>rent|rental|counter(?:offer)?|asking)\b|"
    r"\b(?P<cost>utilities|utility|electricity|water|deposit|fees?|commission|"
    r"maintenance|parking|internet|wifi|bills?|stamp duty|tax|discount|savings?|total)\b", re.I
)
CLAUSE = re.compile(r"(?<!\d)[.!?]|[.!?](?!\d)|[;\n]|\b(?:and|but|plus)\b|,(?!\d)", re.I)
NEGATIVE = re.compile(
    r"\b(?:not|never|cannot|can't|won't|wouldn't|isn't|isnt|isn’t|can’t|won’t|"
    r"doesn't|doesn’t|don't|don’t|hasn't|hasn’t|haven't|haven’t|no longer)\b", re.I
)
AGREEMENT = re.compile(
    r"\byes\b.*\bconsider\b|\bowner is (?:open|agreeable) to\b|"
    r"\bOK(?:ay)? at\b|\bworks for the owner\b|"
    r"\b(?:owner |landlord )?(?:has )?(?:agreed|accepted)\b|\b(?:we |I )accept\b", re.I
)
REJECTION = re.compile(
    r"\brefuses further\b|\boffer (?:is |was |has been )?rejected\b|"
    r"\bno further negotiation\b|\bdeclined (?:the |your )?offer\b|"
    r"\b(?:won't|will not) negotiate further\b", re.I
)
MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
MOVE = re.compile(r"\bmove[ -]in\s*(?:date\s*)?(?:(?:is|on|from)\s+|:\s*)?(?P<date>\d{4}-\d{2}-\d{2}|" + MONTH + r"\s+\d{1,2}(?:,?\s+\d{4})?|\d{1,2}\s+" + MONTH + r"(?:\s+\d{4})?)\b", re.I)
LEASE = re.compile(r"\b(\d+)\s*(?:-\s*month\s+lease|(?:months?|mths?)(?:\s+lease)?)\b", re.I)


def _clauses(text: str) -> list[str]:
    return [part.strip() for part in CLAUSE.split(text) if part.strip()]


def _rents(text: str) -> tuple[set[int], bool]:
    rents: set[int] = set()
    unsupported = False
    for clause in _clauses(text):
        amounts = list(MONEY.finditer(clause))
        for index, match in enumerate(amounts):
            previous_end = amounts[index - 1].end() if index else 0
            next_start = amounts[index + 1].start() if index + 1 < len(amounts) else len(clause)
            before = clause[previous_end:match.start()]
            after = clause[match.end():next_start]
            labels_before = list(LABEL.finditer(before))
            # A label immediately following the number ("$80 utilities") wins;
            # otherwise use the closest preceding label ("rent is $3,000").
            trailing = re.match(r"\s*(?:for\s+(?:the\s+)?)?(" + LABEL.pattern + r")", after, re.I)
            label = trailing or (labels_before[-1] if labels_before else None)
            if label and label.group('cost'):
                continue
            if re.search(r"\b(?:USD|AUD|CAD|HKD|EUR|GBP)\s*$", before, re.I) or re.match(
                r"\s*(?:USD|AUD|CAD|HKD|EUR|GBP)\b", after, re.I
            ):
                unsupported = True
                continue
            if re.search(r"/\s*(?:week|wk|day|year)|\bper\s+(?:week|day|year)\b", after, re.I) or re.search(
                r"\b(?:weekly|daily|yearly|annual)\b", before + after, re.I
            ):
                unsupported = True
                continue
            if re.match(r"\s*(?:-|–|to\b|or\b)\s*\d", after, re.I):
                unsupported = True
                continue
            # Do not reinterpret a negated/historical price as a standing offer.
            if NEGATIVE.search(before) or re.search(r"\b(?:previously|formerly|was|your offer|you offered)\b", before, re.I):
                unsupported = True
                continue
            value = Decimal(match['amount'].replace(',', '')) * (1000 if match['scale'] else 1)
            if value <= 0 or value != value.to_integral_value():
                unsupported = True
                continue
            rents.add(int(value))
    return rents, unsupported


def _valid_date(value: str) -> bool:
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            date.fromisoformat(value)
        else:
            parts = value.replace(',', '').split()
            month, day = (parts[1], parts[0]) if parts[0].isdigit() else parts[:2]
            month_number = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'].index(month[:3].lower()) + 1
            # A missing year is not guessed; use a leap year just to check day/month.
            date(int(parts[2]) if len(parts) == 3 else 2000, month_number, int(day))
        return True
    except ValueError:
        return False


def interpret_offer(text: str) -> Offer:
    rents, unsupported = _rents(text)
    leases = set()
    for clause in _clauses(text):
        for match in LEASE.finditer(clause):
            labels = list(LABEL.finditer(clause[:match.start()]))
            if labels and labels[-1].group('cost'):
                continue
            if re.match(r"\s*(?:of\s+)?(?:deposit|advance|notice)\b", clause[match.end():], re.I):
                continue
            leases.add(int(match[1]))
    moves = {match['date'] for match in MOVE.finditer(text)}
    reason = None
    if len(rents) != 1 or unsupported:
        reason = "Please clarify the single monthly rent in SGD, excluding utilities, deposits and other fees."
    elif len(leases) > 1 or 0 in leases or len(moves) > 1:
        reason = "Please clarify which lease duration and move-in date apply to that monthly rent."
    elif any(not _valid_date(value) for value in moves):
        reason = "Please clarify the move-in date using a valid calendar date."
    elif re.search(r"\bmove[ -]in\b", text, re.I) and not moves:
        reason = "Please clarify the move-in date using a calendar date."

    sentences = re.split(r"(?<!\d)[.!?]|[.!?](?!\d)|[;\n]", text)
    rejected = any(REJECTION.search(s) and not re.search(
        r"\b(?:not|never|hasn't|hasn’t|haven't|haven’t)\b", s, re.I
    ) and not re.search(r"\b(?:if|unless|might|may|would)\b", s, re.I) for s in _clauses(text))
    agreed = any(AGREEMENT.search(s) and not NEGATIVE.search(s)
        and not re.search(r"\b(?:if|unless|might|would)\b", s, re.I)
        and (_rents(s)[0] == rents if MONEY.search(s) else not LABEL.search(s))
        for s in sentences)
    if any(NEGATIVE.search(s) and re.search(r"\b(?:agreed|accepted|agreeable|OK|open to|works)\b", s, re.I)
           for s in sentences) and not rejected:
        reason = "Please clarify the monthly rent and terms the owner is willing to offer."
    return Offer(
        rent=next(iter(rents)) if len(rents) == 1 and not unsupported else None,
        lease_months=next(iter(leases)) if len(leases) == 1 and 0 not in leases else None,
        move_in=next(iter(moves)) if len(moves) == 1 and all(_valid_date(value) for value in moves) else None,
        agreed=agreed and reason is None and not rejected,
        rejected=rejected,
        clarification_reason=None if rejected else reason,
    )
