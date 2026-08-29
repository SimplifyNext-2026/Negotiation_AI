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

## Gemini Parsing and Deterministic Mock Search

The SimplifyNext requirement parser and explainable ranking pipeline are available
as additive backend endpoints. They do not replace the approved-CSV, outreach,
WhatsApp, or frontend flows described above.

- `POST /api/requirements/parse` converts natural-language requirements into a
  validated mock-search policy using Gemini structured output.
- `POST /api/listings/search` filters and ranks the 25 synthetic records in
  `backend/data/listings.json`.

Copy `.env.example` to `.env`, add a Gemini API key, and export the values before
starting the backend. The deterministic search endpoint and all tests work without
an API key. The parsed negotiation-authority fields are informational only; this
application still does not execute price negotiation or binding acceptance.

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

- Replace parser stubs with a production LLM extraction adapter.
- Add persistent database repositories.
- Add real WhatsApp Business API credentials and webhook signature validation.
- Add image handling for approved image identifiers and local demo fallbacks.
- Connect the frontend to live API state instead of static demo data.
- Add full realtime event fanout through SSE or WebSocket.
