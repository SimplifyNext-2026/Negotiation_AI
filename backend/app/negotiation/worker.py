"""One local worker; pending messages and sessions survive process restarts."""
import asyncio
import logging
from backend.app.adapters.messaging.factory import build_messaging_adapter
from backend.app.config import settings
from backend.app.negotiation.engine import NegotiationEngine
from backend.app.persistence.database import store

logger = logging.getLogger(__name__)


def tick() -> None:
    from backend.app.outreach.utility_followup import advance_utility_followups
    try:
        advance_utility_followups()
    except Exception:
        logger.exception("Could not advance utility clarifications")
    engine = NegotiationEngine(build_messaging_adapter(settings))
    for conversation_id in list(store.negotiations):
        try:
            engine.advance(conversation_id)
        except Exception:
            logger.exception('Could not advance conversation %s', conversation_id)


async def run_worker():
    while True:
        tick()
        await asyncio.sleep(0.1)
