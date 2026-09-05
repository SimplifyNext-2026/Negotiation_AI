from typing import Literal
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from backend.app.adapters.messaging.factory import build_messaging_adapter
from backend.app.config import settings
from backend.app.negotiation.comparator import build_comparison
from backend.app.api.dependencies import get_negotiation_agent
from backend.app.negotiation.engine import NegotiationEngine
from backend.app.negotiation.models import NegotiationTerms
from backend.app.negotiation.requirements import has_explicit_offer, parse_negotiation_terms
from backend.app.orchestrator import handle_chat, list_session_listings, seed_listings_if_needed
from backend.app.persistence.database import store

router = APIRouter(prefix="/api/negotiations", tags=["negotiations"])


def engine() -> NegotiationEngine:
    return NegotiationEngine(build_messaging_adapter(settings), strategy=get_negotiation_agent())


class StartRequest(BaseModel):
    session_id: str = Field(min_length=1)
    message: str = Field(min_length=1)


def start_from_chat(session_id: str, message: str, *, requirement_agent=None) -> dict:
    with store.transaction():
        return _start_from_chat(session_id, message, requirement_agent=requirement_agent)


def _start_from_chat(session_id: str, message: str, *, requirement_agent=None) -> dict:
    seed_listings_if_needed(settings.data_dir / settings.default_csv, "company-approval-seed")
    # The existing requirement parser and listing filter/ranker select the shortlist.
    result = handle_chat(session_id, message, requirement_agent=requirement_agent)
    policy = result['policy']
    if policy.rent.max_monthly is None:
        return result
    terms = parse_negotiation_terms(message, policy.rent.max_monthly,
        lease_months=policy.lease_duration_months, move_in=policy.move_in_date)
    if not result['listings']:
        result['reply'] += "\n\nNo broker conversations were started because no listings matched. Update your requirements in chat to find matches."
        result['activity'] = [*result['activity'], "No matching listings; no conversations started."]
        return result
    runner = engine()
    for listing in result['listings'][:5]:
        runner.start(session_id, listing.listing_id, listing_terms(terms, listing.monthly_rent, message), settings.max_negotiation_rounds)
    store.negotiation_shortlists[session_id] = {'listing_ids': [listing.listing_id for listing in result['listings'][:5]]}
    result['activity'] = [*result['activity'], "Broker conversations started in demo mode."]
    result['reply'] += "\n\nSimulated broker negotiations are running. Open the conversation panel for progress and approvals."
    return result


def listing_terms(terms: NegotiationTerms, asking_rent: int, message: str = "") -> NegotiationTerms:
    # A budget is a ceiling, not an opening offer for every property.
    ceiling = min(terms.max_rent, asking_rent)
    opening = min(terms.initial_rent, ceiling) if has_explicit_offer(message) else max(1, int(ceiling * .9) // 25 * 25)
    return terms.model_copy(update={"max_rent": ceiling, "initial_rent": opening})


class ShortlistStartRequest(BaseModel):
    session_id: str = Field(min_length=1)
    listing_ids: list[str] = Field(min_length=1, max_length=5)


@router.post('/shortlist')
def start_shortlist(request: ShortlistStartRequest):
    with store.transaction():
        policy = store.search_policies.get(request.session_id)
        if policy is None or policy.needs_max_budget or policy.rent.max_monthly is None or policy.warnings:
            raise HTTPException(status_code=422, detail="Search in chat with a valid monthly budget first.")
        shortlist = list_session_listings(request.session_id)[:5]
        if request.listing_ids != [listing.listing_id for listing in shortlist]:
            raise HTTPException(status_code=409, detail="Your search results changed. Refresh the listings and try again.")
        terms = parse_negotiation_terms("negotiate", policy.rent.max_monthly,
            lease_months=policy.lease_duration_months, move_in=policy.move_in_date)
        runner = engine()
        sessions = [runner.start(request.session_id, listing.listing_id,
            listing_terms(terms, listing.monthly_rent), settings.max_negotiation_rounds)
            for listing in shortlist]
        store.negotiation_shortlists[request.session_id] = {'listing_ids': request.listing_ids}
        return sessions


@router.post('/start')
def start(request: StartRequest):
    try:
        return start_from_chat(request.session_id, request.message)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class StructuredStartRequest(BaseModel):
    session_id: str = Field(min_length=1)
    listing_ids: list[str] = Field(min_length=1, max_length=10)
    terms: NegotiationTerms


@router.post('/sessions')
def start_sessions(request: StructuredStartRequest):
    with store.transaction():
        if any(listing_id not in store.listings for listing_id in request.listing_ids):
            raise HTTPException(status_code=404, detail="Listing not found")
        sessions = [engine().start(request.session_id, listing_id, request.terms, settings.max_negotiation_rounds)
                for listing_id in request.listing_ids]
        store.negotiation_shortlists[request.session_id] = {'listing_ids': list(dict.fromkeys(request.listing_ids))}
        return sessions


@router.get('/sessions/{session_id}')
def status(session_id: str, listing_ids: list[str] | None = Query(default=None)):
    # Keep polling snapshots consistent with concurrent worker updates and reset.
    with store.state_lock:
        sessions = [s for s in store.negotiations.values() if s['session_id'] == session_id]
        if listing_ids is None:
            listing_ids = store.negotiation_shortlists.get(session_id, {}).get('listing_ids')
        selected = sessions if listing_ids is None else [s for s in sessions if s['listing_id'] in listing_ids]
        deals = {s['conversation_id']: store.deals[s['conversation_id']] for s in selected
                 if s['conversation_id'] in store.deals}
        comparison = build_comparison(selected, deals=deals, listings=store.listings,
                                      facts=store.facts, raw_rows=store.raw_rows)
        # A partially started shortlist must not be presented as complete.
        if listing_ids and len(selected) != len(set(listing_ids)):
            comparison['complete'] = False
            comparison['total_count'] = len(set(listing_ids))
        return {"conversations": sessions,
            "deals": [dict(deals[row['conversation_id']], rank=rank)
                      for rank, row in enumerate((r for r in comparison['rows'] if r['status'] == 'DEAL_FOUND' and r['conversation_id'] in deals), 1)],
            "comparison": comparison,
            "activity": sorted([a for a in store.agent_actions.values() if a['session_id'] == session_id], key=lambda a: a["timestamp"])[-60:]}


@router.get('/conversations/{conversation_id}/messages')
def messages(conversation_id: str):
    session = store.negotiations.get(conversation_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    with store.state_lock:
        thread_ids = {conversation_id, *(task['conversation_id'] for task in store.utility_followups.values()
            if task.get('parent_conversation_id') == conversation_id)}
        return [m for m in store.messages.get(session['listing_id'], []) if m.conversation_id in thread_ids]


class ApprovalRequest(BaseModel):
    decision: Literal['allow_lease', 'keep_lease', 'allow_move_in', 'reject']


@router.post('/conversations/{conversation_id}/approval')
def approve(conversation_id: str, request: ApprovalRequest):
    try:
        return engine().resolve(conversation_id, request.decision)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Conversation not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
