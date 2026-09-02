# Agentic Rental Search Demo

This repository scaffolds a rental search workspace that imports a company-approved CSV, parses renter requirements, contacts authorized listing contacts through adapter-backed messaging, extracts living-condition facts, and compares listings in a 50 / 50 chat and workspace UI.

The product does not negotiate rent.

## Generated Structure

```text
backend/app        FastAPI API, domain models, adapters, orchestration
backend/tests      Focused backend tests
frontend/app       Next.js app shell
frontend/components UI components for chat and property workspace
frontend/services  API clients and demo data
data               Approved CSV seed and simulator replies
architecture.md    Product and system architecture source of truth
```

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
npm install
npm run setup:backend
```

## Run Both Apps

```bash
npm run dev
```

The root dev command starts both services:

- Backend API: `http://127.0.0.1:8000`
- Frontend: `http://127.0.0.1:3000`

## Restart Persistence

Application state lives in SQLite and survives a full backend restart: search policy,
listings, outreach, conversation messages, and source-linked living-condition facts all
reconstruct with no reseeding or database edits. The browser keeps its session id in
`localStorage`, so a reload after a restart restores that session's search rather than
falling back to the unfiltered import.

Verify it with `npm run verify:restart` (add `-- --signal kill` for hard-kill WAL
recovery). Procedure and recorded results:
[docs/restart-persistence-validation.md](docs/restart-persistence-validation.md).

## Production Readiness

Before using real listing data or enabling real WhatsApp traffic, complete the
[production deployment readiness checklist](docs/production-readiness.md). It
documents required environment variables, current CORS/logging/error/audit
limitations, consent and retention assumptions, the explicit no-scraping
boundary, and the real WhatsApp approval gate. The repository is a demo by
default; unchecked checklist items are go-live blockers, not optional guidance.

## Messaging Modes

Local development uses the WhatsApp simulator by default and does not require
external credentials:

```bash
export MESSAGING_MODE=simulator
```

To opt in to the real WhatsApp Cloud adapter, export all of the following before
starting the backend:

```bash
export MESSAGING_MODE=whatsapp_cloud
export WHATSAPP_ACCESS_TOKEN="your-token"
export WHATSAPP_PHONE_NUMBER_ID="your-phone-number-id"
export WHATSAPP_GRAPH_API_VERSION="vNN.N"
export WHATSAPP_VERIFY_TOKEN="your-random-verification-token"
export WHATSAPP_APP_SECRET="your-meta-app-secret"
```

Use a Graph API version supported by the configured Meta app. Never commit the
access token. Real sends remain subject to the same approved-contact and consent
checks as simulator sends. A successful Cloud API response is recorded as
`ACCEPTED`; webhook delivery updates are handled separately.

For the guarded, single-recipient hackathon validation path, follow
[docs/whatsapp-live-validation.md](docs/whatsapp-live-validation.md). Live-test
mode is off by default and requires one configured listing whose imported
contact exactly matches the environment recipient.

The WhatsApp callback URL is `/webhooks/whatsapp`. Its `GET` endpoint implements
Meta's verification challenge using `WHATSAPP_VERIFY_TOKEN`. Its `POST` endpoint
requires a valid `X-Hub-Signature-256` generated from the unmodified request body
and `WHATSAPP_APP_SECRET`. Invalid signatures are rejected before payload parsing.
Inbound text replies are deduplicated persistently, routed through the saved
outbound message context or an unambiguous approved contact, and then passed to
the existing fact-extraction flow. Delivery webhooks update the saved outbound
message status. HTTPS exposure and Meta dashboard registration are deployment
steps and are not performed by this repository.

## Run Separately

```bash
npm run dev:backend
npm run dev:frontend
```

## End-to-End Demo Test Path

The deterministic demo test proves the core story across the FastAPI API and
the user-visible Next.js interface:

1. Import the 50 company-approved seed listings.
2. Ask for rooms with a minimum rent but no maximum budget.
3. Supply the requested maximum budget and filter the matched listings.
4. Start consent-gated outreach through the local messaging simulator.
5. Apply the seeded simulator replies.
6. Verify extracted facts, conversation history, progress, and final card state.

Install the Chromium test runtime once, then run both focused tests:

```bash
npx playwright install chromium
npm run test:demo
```

The frontend test starts both services automatically and gives the backend a
disposable SQLite database under `frontend/test-results`. It never uses the
normal demo database or real WhatsApp credentials.

The focused commands can also run independently:

```bash
npm run test:demo:backend
npm run test:demo:frontend
```

For CI, install system dependencies with Playwright and run the complete test
and build set:

```bash
npx playwright install --with-deps chromium
npm test
npm run test:frontend
npm run test:ui
npm --prefix frontend run build
```

## Frontend Dependency Security Baseline

Use Node.js 20.9 or newer. The reviewed frontend baseline is Next.js 15.5.24,
React and React DOM 19.2.8, Sharp 0.35.4, and PostCSS 8.5.26. Next.js 15.5.24
still pins an older PostCSS release, so the root package explicitly overrides
that transitive dependency to the compatible patched version.

The upgrade from Next.js 15.1.4 and React 19.0.0 required no application code
or configuration changes. Next.js 16 was intentionally not adopted because it
is a semver-major migration outside this security-maintenance issue. A clean
install is expected to report zero findings from `npm audit`. The frontend
typecheck generates Next.js route types before running TypeScript so it also
works before the first development or production build.

## Useful API Calls

Import seed listings:

```bash
curl -X POST http://127.0.0.1:8000/api/imports/listings ^
  -H "Content-Type: application/json" ^
  -d "{\"file_name\":\"approved_listings.csv\",\"source_type\":\"COMPANY_APPROVED_CSV\",\"permission_reference\":\"company-approval-seed\"}"
```

Parse a search request:

```bash
curl -X POST http://127.0.0.1:8000/api/chat ^
  -H "Content-Type: application/json" ^
  -d "{\"session_id\":\"SESSION_001\",\"message\":\"Find rooms near Clementi above S$1,000\"}"
```

Start simulator outreach:

```bash
curl -X POST http://127.0.0.1:8000/api/outreach/start ^
  -H "Content-Type: application/json" ^
  -d "{\"session_id\":\"SESSION_001\",\"listing_ids\":[\"CSV_001\",\"CSV_002\"],\"channel\":\"WHATSAPP\"}"
```

## Implemented Demo Flows

- Approved CSV import with validation.
- Natural-language requirement parsing.
- Correct handling of `above S$1,000` as minimum rent.
- Follow-up prompt when maximum budget is missing.
- CSV-only filtering and ranking.
- Consent-gated simulator outreach.
- Living-condition question rendering that skips known CSV fields.
- Reply extraction stub for cooking, visitors, utilities, laundry, fridge, bathroom, deposit, availability, and photo status.
- 50 / 50 frontend workspace with chat, filters, property cards, detail view, living-condition table, and WhatsApp thread.

## Natural-Language Parsing and Search

`POST /api/chat` uses Claude structured output when `ANTHROPIC_API_KEY` is configured
and automatically falls back to the deterministic parser if it is unavailable.
Every turn is validated as a `UserSearchPolicy` and merged into the session before
the approved CSV is filtered and ranked. Known hard-constraint conflicts are
excluded; missing living-condition facts remain as outreach candidates marked as
needing verification.

- `POST /api/chat` powers the approved-CSV natural-language search used by the UI.
- `POST /api/requirements/parse` exposes the legacy synthetic-search policy parser.
- `POST /api/listings/search` filters and ranks the 25 synthetic records in
  `backend/data/listings.json`.

Copy `.env.example` to `.env` and add an Anthropic API key before starting the
backend to enable unrestricted natural-language extraction. Chat and
all tests continue to work with the deterministic fallback when no key is present.
The application does not execute price negotiation or binding acceptance.

Each chat response names the parser that answered it in `activity`
(`Requirement parsed by Claude` or `Requirement parsed by fallback (Claude unavailable)`),
so a demo cannot silently run on the fallback. The live acceptance procedure and its
recorded results are in [docs/claude-parsing-validation.md](docs/claude-parsing-validation.md);
run it with `npm run validate:claude -- --live`. It spends real API credits, which is why it
is opt-in — the automated test suite never calls Anthropic.

Example deterministic search:

```bash
curl -X POST http://127.0.0.1:8000/api/listings/search \
  -H 'Content-Type: application/json' \
  -d '{
    "policy": {
      "hard_constraints": {"max_rent": 3500, "min_bedrooms": 2, "furnished": true},
      "soft_preferences": {"max_mrt_minutes": 10, "target_rent": 3200},
      "negotiation_authority": {}
    },
    "limit": 5
  }'
```

## Remaining Integration TODOs

- Add image handling for approved image identifiers and inbound WhatsApp media.
- Add authentication and production-grade multi-user event isolation.
