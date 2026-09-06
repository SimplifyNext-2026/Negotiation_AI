"""One local worker; pending messages and sessions survive process restarts."""
import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from backend.app.adapters.messaging.factory import build_messaging_adapter
from backend.app.config import settings
from backend.app.api.dependencies import get_negotiation_agent
from backend.app.negotiation.engine import NegotiationEngine
from backend.app.persistence.database import store

logger = logging.getLogger(__name__)

# Conversations are independent, and choosing a counter can wait seconds on a
# model with no store transaction held. Advancing them one at a time made that
# wait additive across the shortlist; overlapping it costs one wait in total.
_conversations = ThreadPoolExecutor(max_workers=8, thread_name_prefix="negotiation")


def tick() -> None:
    from backend.app.orchestrator import advance_outreach_replies
    from backend.app.outreach.utility_followup import advance_utility_followups
    advance_outreach_replies()
    try:
        advance_utility_followups()
    except Exception:
        logger.exception("Could not advance utility clarifications")
    engine = NegotiationEngine(build_messaging_adapter(settings), strategy=get_negotiation_agent())
    conversations = list(store.negotiations)
    if not conversations:
        return
    list(_conversations.map(lambda conversation_id: _advance(engine, conversation_id), conversations))


def _advance(engine: NegotiationEngine, conversation_id: str) -> None:
    try:
        engine.advance(conversation_id)
    except Exception:
        logger.exception('Could not advance conversation %s', conversation_id)


async def run_worker():
    while True:
        # tick() blocks on the store lock and possibly on a model call. Running it
        # on the event loop would stall every HTTP request for that whole time.
        await asyncio.to_thread(tick)
        await asyncio.sleep(0.1)
