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

## Backend Setup

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cd ..
python -m uvicorn backend.app.main:app --reload
```

The API runs at `http://127.0.0.1:8000`.

## Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

The frontend runs at `http://127.0.0.1:3000`.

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

## Remaining Integration TODOs

- Replace parser stubs with a production LLM extraction adapter.
- Add persistent database repositories.
- Add real WhatsApp Business API credentials and webhook signature validation.
- Add image handling for approved image identifiers and local demo fallbacks.
- Connect the frontend to live API state instead of static demo data.
- Add full realtime event fanout through SSE or WebSocket.
