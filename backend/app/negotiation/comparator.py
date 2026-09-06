"""Explainable comparisons of every negotiation outcome, including non-deals."""
import math
import re
from datetime import date, datetime

from backend.app.negotiation.models import NegotiationSession

TERMINAL = {'DEAL_FOUND', 'REJECTED', 'MAX_NEGOTIATION_ROUNDS', 'FAILED'}
OUTCOMES = {
    'DEAL_FOUND': ('Opportunity found', 0),
    'USER_ESCALATION': ('Approval needed', 1),
    'ACTIVE': ('Negotiating', 2),
    'WAITING_FOR_REPLY': ('Waiting for reply', 2),
    'MAX_NEGOTIATION_ROUNDS': ('Round limit reached', 3),
    'FAILED': ('Negotiation failed', 4),
    'REJECTED': ('Rejected', 5),
}
RANKING_METHOD = (
    'Confirmed non-binding opportunities first, then lease and move-in compatibility, '
    'known total monthly cost, lower total cost, fewer unresolved conditions, and shorter MRT walk. '
    'Utility ranges use their upper estimate for ordering. Unknown utilities never count as zero; '
    'when both totals are unknown, the known rent component breaks the cost tie. '
    'Prices on unsuccessful negotiations are reference prices, not available deals.'
)
CONDITIONS = {
    'COOKING_ALLOWED': ('Cooking policy', 'cooking_allowed'),
    'VISITORS_ALLOWED': ('Visitor policy', 'visitors_allowed'),
    'LAUNDRY_FREQUENCY': ('Laundry access', 'laundry_frequency'),
    'FRIDGE_USAGE': ('Fridge access', 'fridge_usage'),
    'SHARED_BATHROOM_COUNT': ('Bathroom sharing', 'shared_bathroom_count'),
}


def _number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (float, int)) and math.isfinite(value) and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r'\d+(?:\.\d+)?', value.strip()):
        return _number(float(value))
    return None


def _utilities(fact, raw_value):
    result = {'minimum': None, 'maximum': None, 'status': 'unknown', 'label': 'Unknown — estimate needed',
              'source': fact.source_type if fact else 'Listing data',
              'source_message_id': fact.source_message_id if fact else None}
    if fact and fact.auto_follow_up_pending:
        return dict(result, status='pending', label='Estimate requested; reply pending')
    if fact and fact.confidence < .5:
        return result
    value = fact.value if fact else raw_value
    normalized = fact.normalized_value if fact else None
    if fact and (fact.confidence < .8 or fact.needs_follow_up) and normalized not in {'MONTHLY_ESTIMATE', 'MONTHLY_RANGE'}:
        return result
    if normalized == 'FIXED_INCLUDED' or (not fact and str(value).strip().casefold() == 'included'):
        return dict(result, minimum=0, maximum=0, status='included', label='Included in rent')
    if normalized == 'MONTHLY_RANGE' and isinstance(value, list) and len(value) == 2:
        low, high = map(_number, value)
        if low is not None and high is not None and low <= high:
            return dict(result, minimum=low, maximum=high, status='range', label='Estimated range; confirm amount')
    amount = _number(value)
    if amount is not None and (not fact or normalized in {'MONTHLY_FIXED', 'MONTHLY_ESTIMATE'}):
        status = 'estimate' if normalized == 'MONTHLY_ESTIMATE' else ('fixed' if fact else 'listed')
        return dict(result, minimum=amount, maximum=amount, status=status,
                    label={'estimate': 'Monthly estimate', 'fixed': 'Confirmed monthly fee', 'listed': 'Listed monthly fee'}[status])
    return result


def _date_parts(value):
    if not value:
        return None
    cleaned = value.strip().replace(',', '')
    try:
        parsed = date.fromisoformat(cleaned)
        return parsed.year, parsed.month, parsed.day
    except ValueError:
        pass
    for fmt in ('%b %d %Y', '%B %d %Y', '%d %b %Y', '%d %B %Y', '%b %d', '%B %d', '%d %b', '%d %B'):
        try:
            parsed = datetime.strptime(cleaned, fmt)
            return (parsed.year if '%Y' in fmt else None), parsed.month, parsed.day
        except ValueError:
            pass
    return None


def _move_fit(offered, authorized, original):
    if not authorized:
        return 'unspecified', 'No preferred move-in date supplied'
    if not offered:
        return 'unknown', 'Broker move-in date not confirmed'
    actual, target = _date_parts(offered), _date_parts(authorized)
    if actual is None or target is None:
        return 'unknown', 'Date compatibility needs confirmation'
    if actual == target:
        if original != authorized:
            return 'approved', f'Approved change from {original or "unspecified"}'
        return 'matches', 'Matches your requested move-in date'
    if actual[1:] == target[1:] and (actual[0] is None or target[0] is None):
        return 'unknown', 'Day and month match; confirm the year'
    return 'mismatch', f'Differs from your authorized date ({authorized})'


def _row(raw, deals, listings, facts, raw_rows):
    session = NegotiationSession.model_validate(raw)
    listing = listings.get(session.listing_id)
    rows = raw_rows.get(session.listing_id, {})
    latest = {fact.field.value: fact for fact in sorted(facts.get(session.listing_id, []), key=lambda fact: fact.verified_at)}
    deal = deals.get(session.conversation_id) if session.status.value == 'DEAL_FOUND' else None
    offer = session.last_offer
    valid_offer = offer and offer.rent is not None and not offer.rejected and not offer.clarification_reason
    position = deal or (offer.model_dump() if valid_offer else {})
    previous = session.last_action
    rent = position.get('rent')
    rent_source = 'Negotiated rent' if deal else 'Latest broker quote'
    if rent is None:
        rent = listing.monthly_rent if listing else None
        rent_source = 'Asking rent only'
    lease = position.get('lease_months') or (previous.lease_months if position and previous else None)
    move = position.get('move_in') or (previous.move_in if position and previous else None)
    original = session.original_terms or session.terms
    lease_fit = 'unknown' if lease is None else ('matches' if lease == session.terms.lease_months else 'mismatch')
    lease_note = {'unknown': 'Broker lease duration not confirmed', 'matches': 'Matches your requested lease',
                  'mismatch': f'Differs from your authorized {session.terms.lease_months}-month lease'}[lease_fit]
    if lease_fit == 'matches' and original.lease_months != session.terms.lease_months:
        lease_fit, lease_note = 'approved', f'Approved change from {original.lease_months} months'
    move_fit, move_note = _move_fit(move, session.terms.move_in, original.move_in)
    utility = _utilities(latest.get('UTILITY_FEE'), rows.get('utility_fee'))
    minimum = rent + utility['minimum'] if rent is not None and utility['minimum'] is not None else None
    maximum = rent + utility['maximum'] if rent is not None and utility['maximum'] is not None else None
    unresolved = []
    if utility['status'] in {'unknown', 'pending', 'range'}:
        unresolved.append('Utilities: ' + utility['label'])
    if lease_fit in {'unknown', 'mismatch'}:
        unresolved.append(lease_note)
    if move_fit in {'unknown', 'mismatch', 'unspecified'}:
        unresolved.append(move_note)
    for field, (label, column) in CONDITIONS.items():
        fact = latest.get(field)
        if fact:
            if fact.needs_follow_up or fact.confidence < .8 or fact.value is None or str(fact.value).casefold() == 'unknown':
                unresolved.append(f'{label}: needs confirmation')
        elif str(rows.get(column) or '').strip().casefold() in {'', 'unknown'}:
            unresolved.append(f'{label}: not confirmed')
    for field, fact in latest.items():
        if field not in {*CONDITIONS, 'UTILITY_FEE'} and fact.needs_follow_up:
            unresolved.append(f'{field.replace("_", " ").capitalize()}: needs confirmation')
    if listing is None or listing.deposit.amount is None:
        unresolved.append('Deposit amount: not confirmed')
    if session.reason:
        unresolved.append(session.reason)
    if offer and offer.clarification_reason:
        unresolved.append('Broker offer is ambiguous; terms were not confirmed')
    if not deal:
        unresolved.append('No confirmed opportunity from this negotiation')
    return {
        'conversation_id': session.conversation_id, 'listing_id': session.listing_id,
        'listing_name': session.listing_name, 'status': session.status.value,
        'outcome': OUTCOMES[session.status.value][0], 'rent': rent, 'rent_source': rent_source,
        'asking_rent': listing.monthly_rent if listing else None,
        'utilities': utility, 'monthly_total_min': minimum, 'monthly_total_max': maximum,
        'total_is_estimated': utility['status'] in {'estimate', 'range', 'listed'},
        'lease_months': lease, 'requested_lease_months': original.lease_months,
        'lease_fit': lease_fit, 'lease_note': lease_note,
        'move_in': move, 'requested_move_in': original.move_in,
        'move_in_fit': move_fit, 'move_in_note': move_note,
        'listing_available_from': listing.available_from if listing else None,
        'mrt_minutes': listing.mrt_minutes if listing else None,
        'unresolved_conditions': list(dict.fromkeys(unresolved)),
    }


def _key(row):
    fit = sum({'matches': 0, 'approved': 0, 'unspecified': 0, 'unknown': 1, 'mismatch': 2}[row[field]]
              for field in ('lease_fit', 'move_in_fit'))
    return (OUTCOMES[row['status']][1], fit, row['monthly_total_max'] is None,
            row['monthly_total_max'] if row['monthly_total_max'] is not None else (row['rent'] if row['rent'] is not None else math.inf),
            len(row['unresolved_conditions']), row['mrt_minutes'] if row['mrt_minutes'] is not None else math.inf,
            row['listing_id'])


def build_comparison(sessions, *, deals, listings, facts, raw_rows):
    """Pure projection; never alter offers or invent prices for missing costs."""
    rows = sorted((_row(s, deals, listings, facts, raw_rows) for s in sessions), key=_key)
    for index, row in enumerate(rows):
        row['rank'] = index + 1
        if index == 0:
            explanation = ('First confirmed opportunity under the comparison criteria.' if row['status'] == 'DEAL_FOUND'
                           else 'First in comparison order; this is not a confirmed opportunity.')
        else:
            prior = rows[index - 1]
            differing = next((i for i, (left, right) in enumerate(zip(_key(prior), _key(row))) if left != right), 6)
            reasons = [
                f'Its negotiation outcome ({row["outcome"].lower()}) has lower priority',
                'Its lease or move-in terms have more compatibility concerns',
                'Its total monthly cost is unknown',
                ('Its total monthly cost is higher' if row['monthly_total_max'] is not None
                 else 'Both utility costs are unknown; its known rent component is higher'),
                'It has more unresolved conditions',
                'Its MRT walk is longer or unknown',
                'The comparison criteria tie; listing ID provides a stable order',
            ]
            explanation = f'Below #{index}: {reasons[differing]}.'
        amount = f'{row["monthly_total_max"]:,.2f}'.rstrip('0').rstrip('.') if row['monthly_total_max'] is not None else None
        cost = (f'S${amount}/month including utilities'
                if row['monthly_total_max'] is not None else 'Total cost unknown; utilities are not treated as free')
        if row['utilities']['status'] == 'range':
            cost += ' (upper estimate used for ranking)'
        elif row['total_is_estimated']:
            cost += ' (estimated)'
        row['ranking_reasons'] = [explanation, cost, row['lease_note'], row['move_in_note'],
                                  f'{len(row["unresolved_conditions"])} unresolved conditions']
    completed = sum(row['status'] in TERMINAL for row in rows)
    return {'rows': rows, 'complete': bool(rows) and completed == len(rows),
            'completed_count': completed, 'total_count': len(rows),
            'approval_count': sum(row['status'] == 'USER_ESCALATION' for row in rows),
            'ranking_method': RANKING_METHOD}
