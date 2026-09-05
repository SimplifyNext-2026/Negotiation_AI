# Simulator refactor report

The messaging boundary now has a single implementation: `SimulatedWhatsAppAdapter`. It stores outbound messages, schedules configured broker replies in SQLite, and returns due inbound messages to a channel-independent negotiation engine. There are no external messaging requests, credentials, phone-addressed contacts, provider callbacks, or provider delivery fields.

The initial repository had search, outreach, requirement parsing, and fact extraction, but no executable negotiation agent, guardrails, negotiation state machine, offer interpreter, or deal comparator. Those missing components were added under `backend/app/negotiation/`. Existing search logic remains intact; the requirement parser gained `2BR` abbreviation support for the requested demo. Existing messaging source labels and contact schemas were generalized.

No dedicated messaging SDK dependency was present. `httpx` remains needed for FastAPI tests and the existing optional LLM stack. Package manifests and lockfiles required no dependency removal.

## Deleted files (12)

- `backend/app/adapters/messaging/whatsapp_cloud.py`
- `backend/app/whatsapp/__init__.py`
- `backend/app/whatsapp/delivery_status.py`
- `backend/app/whatsapp/parser.py`
- `backend/app/whatsapp/webhook.py`
- `backend/tests/test_whatsapp_cloud_adapter.py`
- `backend/tests/test_whatsapp_live_test_script.py`
- `backend/tests/test_whatsapp_webhook.py`
- `backend/tests/test_whatsapp_webhook_proxy.py`
- `docs/whatsapp-live-validation.md`
- `scripts/prepare_whatsapp_live_test.py`
- `scripts/whatsapp_webhook_proxy.py`

## Changed files (48)

- `.env.example`
- `.gitignore`
- `README.md`
- `architecture.md`
- `backend/app/adapters/messaging/base.py`
- `backend/app/adapters/messaging/factory.py`
- `backend/app/adapters/messaging/simulator.py`
- `backend/app/agents/reply_extractor.py`
- `backend/app/agents/requirement_agent.py`
- `backend/app/api/chat.py`
- `backend/app/api/imports.py`
- `backend/app/api/outreach.py`
- `backend/app/config.py`
- `backend/app/domain/contact.py`
- `backend/app/domain/conversation.py`
- `backend/app/domain/negotiation.py`
- `backend/app/events/event_types.py`
- `backend/app/main.py`
- `backend/app/orchestrator.py`
- `backend/app/outreach/outreach_manager.py`
- `backend/app/persistence/database.py`
- `backend/app/property/normalizer.py`
- `backend/app/property/validator.py`
- `backend/data/listings.json`
- `backend/tests/conftest.py`
- `backend/tests/test_conversations_api.py`
- `backend/tests/test_csv_importer.py`
- `backend/tests/test_demo_flow.py`
- `backend/tests/test_demo_replies_api.py`
- `backend/tests/test_demo_reset_api.py`
- `backend/tests/test_outreach_api.py`
- `backend/tests/test_persistence.py`
- `backend/tests/test_realtime_events.py`
- `data/approved_listings.csv`
- `docs/production-readiness.md`
- `frontend/app/page.tsx`
- `frontend/app/styles.css`
- `frontend/components/properties/PhotoCarousel.tsx`
- `frontend/components/whatsapp/WhatsAppThread.tsx`
- `frontend/next.config.ts`
- `frontend/playwright.config.ts`
- `frontend/services/api.ts`
- `frontend/services/demoData.ts`
- `frontend/services/displayText.ts`
- `frontend/services/events.ts`
- `frontend/services/types.ts`
- `frontend/tests/responsive-accessibility.spec.ts`
- `scripts/verify_restart_persistence.py`

## New files (24)

- `backend/app/api/negotiations.py`
- `backend/app/api/simulator.py`
- `backend/app/negotiation/agent.py`
- `backend/app/negotiation/comparator.py`
- `backend/app/negotiation/engine.py`
- `backend/app/negotiation/guardrails.py`
- `backend/app/negotiation/models.py`
- `backend/app/negotiation/offer_interpreter.py`
- `backend/app/negotiation/renderer.py`
- `backend/app/negotiation/requirements.py`
- `backend/app/negotiation/worker.py`
- `backend/app/simulator/broker.py`
- `backend/app/simulator/fixtures.py`
- `backend/data/brokers.json`
- `backend/data/simulator_listings.csv`
- `backend/tests/test_simulated_negotiation.py`
- `docs/simulator-refactor.md`
- `frontend/components/negotiation/NegotiationDemo.tsx`
- `frontend/public/listing-photos/photo-1505693416388-ac5ce068fe85.jpg`
- `frontend/public/listing-photos/photo-1522708323590-d24dbb6b0267.jpg`
- `frontend/public/listing-photos/photo-1560448075-bb485b067938.jpg`
- `frontend/public/listing-photos/sources.json`
- `frontend/services/transport.ts`
- `frontend/tests/negotiation-demo.spec.ts`

## Example end-to-end negotiation

Search for “Clementi under S$3,500” in chat, then click **Run negotiation demo**, or follow up with “Negotiate these top 5 choices”. The demo starts conversations for the exact chat shortlist, using each listing's contact, asking rent, and availability. Fewer than five results start fewer conversations; no search results means no start. The button does not replace the search or seed unrelated properties.

Opening offers default to about 10% below asking. Broker pricing rules are relative to asking rent, with move-in and lease conditions routed through existing approval controls. Distinct conversational voices are persisted across rounds and restarts. The P01–P04 scenarios remain explicit automated-test fixtures rather than the default user flow.

## Run backend and frontend

From the repository root, install dependencies once:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
npm ci
cp .env.example .env
```

Keep the optional LLM key blank for offline use.

```bash
# Backend, terminal 1
npm run dev:backend
# Frontend, terminal 2
npm run dev:frontend
```

Open http://127.0.0.1:3000, search in chat, and click **Run negotiation demo**. `npm run dev` also starts both processes.

## Reset

Click **Reset demo (demo only)** or call:

```bash
curl -X POST http://127.0.0.1:8000/api/simulator/reset
```

Reset clears searches, messages, facts, offers, sessions, actions, guardrail decisions, deals, broker states and pending replies. It restores the original 50 listings; starting the demo re-adds four broker scenario listings. Reload the browser after a command-line reset.

## Verification

- Backend: **181 passed**, including 24 simulator/negotiation cases. One existing Starlette/AnyIO deprecation warning.
- Browser: **10 passed**, including a complete negotiation, approval, reload and reset test with external requests blocked.
- Frontend encoding and TypeScript checks: passed.
- Next.js production build: passed.
- Separate-process restart acceptance: **9/9 checks passed**.
- Desktop and mobile conversation/approval layout: visually inspected; no horizontal overflow.
- Source/config/documentation audit: removed integration references are absent, except filenames recorded in this deletion manifest.
- `git diff --check`: passed.

Use one local backend worker. Pending replies and approvals survive restarts; concurrent duplicate starts and reply processing are tested. The optional LLM endpoints are separate from the offline negotiation demo.

## Listing photo correction

The original three listing photographs are bundled under `frontend/public/listing-photos/`, with source URLs in `sources.json`. Listing fixtures retain their original photo assignments. The frontend serves the photos from its own origin, so they work offline and on alternate development ports. Existing local listings were repaired without resetting conversations. The generic illustration was removed.

## Chat and demo recovery correction

The demo negotiates the current chat shortlist and preserves search filters. A no-match negotiation request explains why no conversations started. Browser API requests now use the frontend origin and a server-side proxy, so alternate ports and previews do not depend on browser access to the backend port. Requests time out with an actionable service error, and the startup error banner provides Retry connection. The exact furnished-under-$3,500 → Clementi → shortlist negotiation sequence and service-down/retry behavior are covered in browser tests.
