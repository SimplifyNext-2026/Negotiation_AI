# Agentic Rental Search Demo Architecture

## Product Goal

This demo converts a price-negotiation platform into an agentic rental search workspace.

The system does not negotiate rent. Its purpose is to:

1. Understand a renter's lifestyle and search requirements from natural language.
2. Search only the company's approved 50-listing CSV dataset.
3. Contact authorized listing contacts through approved messaging channels.
4. Ask standardized living-condition questions.
5. Extract structured facts from replies with sources, timestamps, and confidence.
6. Present listings side by side so the user can compare real living conditions.

The core product statement is:

> The product does not just show search results. It sends the same questions to multiple rental contacts and turns scattered replies into comparable living-condition data.

## Non-Goals

The demo must not include:

- Price negotiation
- Target price flows
- Counter offers
- Negotiation rounds
- Negotiation progress
- Automatic rent offers
- `DEAL_FOUND` as a price-agreement state
- Real-time scraping from PropertyGuru or any listing marketplace
- Unauthorized listing republication

Use information-oriented states instead:

- `INFORMATION_COMPLETE`
- `AVAILABLE_CONFIRMED`
- `WAITING_FOR_REPLY`
- `FOLLOW_UP_REQUIRED`
- `USER_REVIEW_REQUIRED`
- `NOT_AVAILABLE`

## Compliance Assumptions

The demo operates under these assumptions:

- The company provides a CSV file containing 50 approved rental listings.
- The CSV contains listing links, photo links or identifiers, basic property data, contact records, and authorization references.
- The company has permission to use the listing data in this demo.
- The company has separate permission to contact each listing contact through the approved channel.
- Outreach is sent only through the official WhatsApp Business API or another company-approved messaging channel.
- Consent source, scope, status, timestamp, and reference are stored in `ConsentRecord`.

The data model must separately track:

- Permission to use listing data.
- Permission to send messages to listing contacts.

Real operation is additionally governed by
[`docs/production-readiness.md`](docs/production-readiness.md). In particular,
the current mutable SQLite state is not an append-only audit log, consent expiry
is not time-enforced automatically, and retention/deletion procedures must be
approved and implemented before go-live.

## User Experience

### Layout

Desktop uses a strict 50 / 50 split:

- Left: AI Chat command center.
- Right: Property Workspace.

The left panel is not just a search input. It handles:

- Natural-language requirement parsing.
- Missing required-condition questions.
- Search result summaries.
- Outreach target confirmation.
- Outreach progress.
- Ambiguous reply handling.
- Final comparison summaries.

The right panel shows:

- Listing cards.
- Filtering tabs.
- Outreach status.
- Structured living-condition facts.
- Source and timestamp visibility.
- Detail drawer with photos, WhatsApp thread, extracted facts, and source data.

### Required Workspace Filters

- `All`
- `Matches`
- `Contacting`
- `Waiting for reply`
- `Information complete`
- `Available confirmed`
- `Needs user review`
- `Not available`

### Required Listing Card Fields

Each property card should show:

- Rank
- Title
- Primary photo
- Original listing link
- Monthly rent
- Deposit amount
- Location
- Estimated MRT access time
- Room type and bathroom basics
- Cooking allowed
- Visitors allowed
- Utility fee
- Laundry frequency
- Fridge usage
- Shared bathroom count
- Additional photo request status
- Contact owner or agent
- Answer progress
- Last contact timestamp
- Current state

## Demo Flow

### Step 1: Import Approved Listings

The system imports the company-provided CSV.

Expected activity log:

```text
Loading approved listings...
50 listings imported
50 listing links validated
50 contact records loaded
Consent records attached
```

### Step 2: Structure User Requirements

Example user input:

```text
Find rooms near Clementi above S$1,000. I need cooking, and visitors would be nice.
```

Important parsing rule:

- `above S$1,000` means minimum rent is S$1,000.
- It must not be interpreted as a maximum budget.
- If there is no maximum budget, the agent must ask a follow-up question before filtering.

Example policy:

```json
{
  "area": {
    "names": ["Clementi", "West Coast", "Clementi New Town"],
    "max_mrt_minutes": null
  },
  "rent": {
    "min_monthly": 1000,
    "max_monthly": 1400,
    "currency": "SGD"
  },
  "hard_constraints": {
    "cooking_allowed": true
  },
  "preferences": {
    "visitors_allowed": true,
    "utility_fee_known": true,
    "deposit_amount_visible": true,
    "additional_room_photos": true
  },
  "unknowns_to_ask": [
    "move_in_date",
    "lease_duration",
    "room_type"
  ]
}
```

### Step 3: Filter and Rank Listings

Default demo pipeline:

```text
50 raw CSV rows
  -> validate required fields
48 usable listings
  -> hard filter
9 match user requirements
  -> rank by completeness, location, rent, and availability
5 outreach candidates
```

The default demo contacts 5 candidates first. A later control may allow `Contact all 50`.

### Step 4: Start Outreach

The system only asks factual listing questions. It must not propose or negotiate price.

Questions already answered by the CSV should be omitted from the outgoing message and displayed with `source: company_csv`.

Example message:

```text
Hi, I am checking whether this room near Clementi is still available.

Could you please confirm:
1. Is cooking allowed?
2. Are visitors allowed?
3. Is there a utility fee? If yes, how much?
4. How often can the washing machine be used?
5. How much fridge space is available?
6. How many people share the bathroom?
7. What is the deposit amount?
8. Could you send a recent photo of the room?

Thank you.
```

### Step 5: Extract and Normalize Replies

Example contact reply:

```text
Cooking is okay. Visitors are fine before 10pm.
Utilities are around $80. Laundry twice a week.
You can use one shelf in the fridge. Bathroom is shared by 3 people.
Deposit is two months. I will send a newer room photo tonight.
```

Example extracted facts:

```json
{
  "cooking_allowed": {
    "value": true,
    "source": "whatsapp_message",
    "confidence": 0.99
  },
  "visitors_allowed": {
    "value": true,
    "restriction": "before 22:00",
    "source": "whatsapp_message",
    "confidence": 0.96
  },
  "utility_fee": {
    "amount": 80,
    "currency": "SGD",
    "period": "monthly_estimate",
    "source": "whatsapp_message",
    "confidence": 0.88
  },
  "laundry": {
    "frequency": "2 times per week",
    "source": "whatsapp_message",
    "confidence": 0.99
  },
  "fridge": {
    "usage": "one shelf",
    "source": "whatsapp_message",
    "confidence": 0.96
  },
  "shared_bathroom": {
    "people_count": 3,
    "source": "whatsapp_message",
    "confidence": 0.99
  },
  "deposit": {
    "amount": 2500,
    "currency": "SGD",
    "calculation": "2 months x S$1,250",
    "source": "whatsapp_message",
    "confidence": 0.95
  },
  "additional_photo": {
    "status": "PROMISED",
    "source": "whatsapp_message"
  }
}
```

Utility fees must distinguish:

- Fixed monthly fee.
- Usage-based charge.
- Monthly estimate.
- Unknown amount.

Deposit must store both:

- The basis, such as `2_MONTHS`.
- The calculated amount when rent is known.

### Step 6: Update Cards

Before reply:

```text
Cooking       ?
Visitors      ?
Utility       ?
Laundry       ?
Fridge        ?
Bathroom      ?
Deposit       S$2,500 (CSV)
Photos        5 listing photos
Status        Waiting for reply - 2/8 confirmed
```

After reply:

```text
Cooking       Allowed
Visitors      Before 10pm
Utility       ~ S$80/month estimate
Laundry       2 times/week
Fridge        1 shelf
Bathroom      Shared by 3 people
Deposit       S$2,500 - 2 months
Photos        New photo promised
Status        Information complete - 8/8 confirmed
```

### Step 7: Compare Listings

The final ranking is based on rental fit, not negotiation outcome.

`Property Fit Score` should consider:

- Hard constraint match.
- Information completeness.
- Availability confirmation.
- Location fit.
- Living-condition fit.
- Source freshness.

The UI must explain why a listing ranks highly. Do not show only a score.

## Domain Model

### CompanyListingImport

Tracks the approved CSV import and permission reference.

```json
{
  "import_id": "IMP_20260821_01",
  "source_type": "COMPANY_APPROVED_CSV",
  "company_name": "Example Company",
  "received_at": "2026-08-21T00:00:00Z",
  "permission_reference": "company-approval-001",
  "row_count": 50,
  "valid_row_count": 48,
  "status": "IMPORTED"
}
```

### Listing

```json
{
  "listing_id": "CSV_001",
  "import_id": "IMP_20260821_01",
  "source": "COMPANY_APPROVED_CSV",
  "source_url": "https://example.com/listing/1",
  "title": "Clementi Common Room",
  "property_type": "ROOM",
  "room_type": "COMMON_ROOM",
  "monthly_rent": 1250,
  "currency": "SGD",
  "deposit": {
    "amount": 2500,
    "currency": "SGD",
    "basis": "2_MONTHS"
  },
  "address": "Clementi, Singapore",
  "nearest_mrt": "Clementi MRT",
  "mrt_minutes": 8,
  "available_from": "2026-09-01",
  "photos": ["https://example.com/photo1.jpg"],
  "last_verified_at": "2026-08-21T00:00:00Z"
}
```

### LivingConditionFact

Living conditions should be stored as facts with value, source, confidence, and verification metadata instead of repeatedly adding columns to `Listing`.

```json
{
  "fact_id": "FACT_001",
  "listing_id": "CSV_001",
  "field": "VISITORS_ALLOWED",
  "value": true,
  "normalized_value": "BEFORE_22_00",
  "source_type": "WHATSAPP_MESSAGE",
  "source_message_id": "MSG_101",
  "confidence": 0.96,
  "verified_at": "2026-08-21T00:00:00Z",
  "needs_follow_up": false
}
```

Supported fields:

- `COOKING_ALLOWED`
- `VISITORS_ALLOWED`
- `UTILITY_FEE`
- `MONTHLY_RENT`
- `DEPOSIT_AMOUNT`
- `LOCATION`
- `MRT_DISTANCE`
- `LAUNDRY_FREQUENCY`
- `FRIDGE_USAGE`
- `SHARED_BATHROOM_COUNT`
- `AVAILABILITY`
- `ADDITIONAL_PHOTO_STATUS`

### Contact

```json
{
  "contact_id": "CONTACT_001",
  "listing_id": "CSV_001",
  "name": "Contact name",
  "type": "OWNER_OR_AGENT",
  "phone": "+65...",
  "whatsapp_available": true,
  "source": "COMPANY_APPROVED_CSV"
}
```

### ConsentRecord

```json
{
  "consent_id": "CONSENT_001",
  "contact_id": "CONTACT_001",
  "channel": "WHATSAPP",
  "status": "AUTHORIZED",
  "scope": "RENTAL_INFORMATION_INQUIRY",
  "source": "COMPANY_CONFIRMATION",
  "reference": "company-approval-001",
  "captured_at": "2026-08-20T00:00:00Z",
  "expires_at": null,
  "notes": "Approved for demo outreach"
}
```

### OutreachSession

Outreach sessions track factual inquiry progress only.

```json
{
  "outreach_id": "OUT_001",
  "listing_id": "CSV_001",
  "contact_id": "CONTACT_001",
  "channel": "WHATSAPP",
  "status": "REPLIED",
  "questions_sent": 8,
  "questions_answered": 8,
  "last_message_at": "2026-08-21T00:00:00Z",
  "follow_up_required": true,
  "follow_up_reason": "NEW_PHOTO_PROMISED"
}
```

### Listing State Machine

Primary states:

```text
IMPORTED
  -> VALIDATED
  -> MATCHED
  -> OUTREACH_READY
  -> CONTACTING
  -> WAITING_FOR_REPLY
  -> PARTIALLY_CONFIRMED
  -> INFORMATION_COMPLETE
  -> AVAILABLE_CONFIRMED
  -> USER_REVIEW
```

Exception states:

- `INVALID_DATA`
- `NO_CONSENT`
- `NO_REPLY`
- `NOT_AVAILABLE`
- `AMBIGUOUS_REPLY`
- `FOLLOW_UP_REQUIRED`
- `ARCHIVED`

## System Architecture

```text
                         USER
                          |
                          v
                +--------------------+
                | FRONTEND 50 / 50   |
                | Chat | Workspace   |
                +---------+----------+
                          |
                          v
                +--------------------+
                | FastAPI Orchestrator|
                +---------+----------+
                          |
          +---------------+----------------+
          v               v                v
   Requirement Agent  Property Engine  Outreach Engine
          |               |                |
          v               v                v
   Policy Validator  CSV Adapter     Consent Check
                          |                |
                          v                v
                    Normalizer      Message Renderer
                          |                |
                          v                v
                    Filter/Rank   WhatsApp Adapter
                          |                |
                          +--------+-------+
                                   v
                             Contact Reply
                                   |
                                   v
                          Fact Extraction Agent
                                   |
                                   v
                         Fact Validator / Follow-up
                                   |
                                   v
                         Property Workspace UI
```

## Adapter Boundaries

External services must sit behind adapters.

```text
CORE
 |
 +-- PropertySourceAdapter
 |     +-- CompanyListingCsvAdapter
 |
 +-- MessagingAdapter
 |     +-- WhatsAppCloudAdapter
 |     +-- SimulatorAdapter
 |
 +-- ImageAdapter
       +-- ApprovedImageUrlAdapter
       +-- LocalDemoImageAdapter
```

The demo must use `CompanyListingCsvAdapter`. It must not log into PropertyGuru,
scrape listing pages, infer permission from public URLs, or add a marketplace
fetcher outside a separately approved property-source adapter review. Approved
image loading does not authorize ingestion of the associated listing page.

## Backend Structure

```text
rental-finder/
|
+-- backend/
|   +-- app/
|   |   +-- main.py
|   |   +-- config.py
|   |   +-- orchestrator.py
|   |   |
|   |   +-- domain/
|   |   |   +-- listing.py
|   |   |   +-- contact.py
|   |   |   +-- consent.py
|   |   |   +-- living_condition.py
|   |   |   +-- outreach.py
|   |   |   +-- search_policy.py
|   |   |
|   |   +-- agents/
|   |   |   +-- requirement_agent.py
|   |   |   +-- reply_extractor.py
|   |   |   +-- followup_agent.py
|   |   |
|   |   +-- property/
|   |   |   +-- csv_importer.py
|   |   |   +-- validator.py
|   |   |   +-- normalizer.py
|   |   |   +-- deduplicator.py
|   |   |   +-- filter.py
|   |   |   +-- ranker.py
|   |   |
|   |   +-- outreach/
|   |   |   +-- consent_service.py
|   |   |   +-- outreach_manager.py
|   |   |   +-- question_builder.py
|   |   |   +-- message_renderer.py
|   |   |
|   |   +-- adapters/
|   |   |   +-- property/
|   |   |   |   +-- base.py
|   |   |   |   +-- company_csv.py
|   |   |   +-- messaging/
|   |   |   |   +-- base.py
|   |   |   |   +-- whatsapp_cloud.py
|   |   |   |   +-- simulator.py
|   |   |   +-- llm/
|   |   |       +-- base.py
|   |   |       +-- openai.py
|   |   |
|   |   +-- whatsapp/
|   |   |   +-- webhook.py
|   |   |   +-- parser.py
|   |   |   +-- delivery_status.py
|   |   |
|   |   +-- events/
|   |   |   +-- event_bus.py
|   |   |   +-- event_types.py
|   |   |
|   |   +-- api/
|   |   |   +-- chat.py
|   |   |   +-- listings.py
|   |   |   +-- outreach.py
|   |   |   +-- conversations.py
|   |   |   +-- websocket.py
|   |   |
|   |   +-- persistence/
|   |       +-- database.py
|   |       +-- repositories/
|   |
|   +-- tests/
|
+-- frontend/
|   +-- app/
|   |   +-- page.tsx
|   +-- components/
|   |   +-- chat/
|   |   |   +-- ChatPanel.tsx
|   |   |   +-- AgentActivity.tsx
|   |   +-- properties/
|   |   |   +-- PropertyWorkspace.tsx
|   |   |   +-- PropertyCard.tsx
|   |   |   +-- PropertyDetail.tsx
|   |   |   +-- LivingConditionTable.tsx
|   |   |   +-- PhotoCarousel.tsx
|   |   +-- outreach/
|   |   |   +-- OutreachStatus.tsx
|   |   +-- whatsapp/
|   |       +-- WhatsAppThread.tsx
|   +-- services/
|       +-- api.ts
|       +-- events.ts
|
+-- data/
    +-- approved_listings.csv
    +-- demo_replies.json
```

## CSV Contract

Required columns:

- `listing_id`
- `listing_url`
- `title`
- `property_type`
- `room_type`
- `monthly_rent`
- `currency`
- `deposit_amount`
- `deposit_basis`
- `address_or_area`
- `nearest_mrt`
- `mrt_minutes`
- `available_from`
- `bedrooms`
- `bathrooms`
- `furnished`
- `photo_url_1`
- `photo_url_2`
- `photo_url_3`
- `contact_name`
- `contact_type`
- `contact_phone`
- `whatsapp_available`
- `contact_authorization_reference`
- `data_received_at`

Optional columns:

- `cooking_allowed`
- `visitors_allowed`
- `utility_fee`
- `laundry_frequency`
- `fridge_usage`
- `shared_bathroom_count`
- `additional_photo_url`

Blank optional columns should create outreach questions.

CSV validation must check:

- Duplicate listing IDs.
- Valid listing URLs.
- Numeric monthly rent.
- Currency.
- Deposit amount and basis.
- Whether deposit has been confused with monthly rent.
- Contact phone format.
- WhatsApp authorization reference.
- Photo URL or fallback image.
- Data received timestamp.

## API Surface

### Import

```http
POST /api/imports/listings
```

```json
{
  "file_name": "approved_listings.csv",
  "source_type": "COMPANY_APPROVED_CSV",
  "permission_reference": "company-approval-001"
}
```

### Chat

```http
POST /api/chat
```

```json
{
  "session_id": "SESSION_001",
  "message": "Find rooms near Clementi above S$1,000"
}
```

### Listings

```http
GET /api/listings?session_id=SESSION_001
GET /api/listings/{listing_id}
```

### Start Outreach

```http
POST /api/outreach/start
```

```json
{
  "session_id": "SESSION_001",
  "listing_ids": ["CSV_001", "CSV_004", "CSV_009"],
  "channel": "WHATSAPP"
}
```

The server must send messages only when:

- `ConsentRecord.status == AUTHORIZED`
- `ConsentRecord.scope` includes rental information inquiry
- The contact supports the selected channel

### Conversation and Facts

```http
GET /api/listings/{listing_id}/conversation
GET /api/listings/{listing_id}/facts
POST /api/listings/{listing_id}/follow-ups
```

### WhatsApp Webhook

```http
GET /webhooks/whatsapp
POST /webhooks/whatsapp
```

### Realtime Events

Use server-sent events or WebSocket:

```http
GET /api/events/stream
WS /ws/session/{session_id}
```

Event types:

- `LISTINGS_IMPORTED`
- `LISTING_MATCHED`
- `OUTREACH_STARTED`
- `MESSAGE_SENT`
- `MESSAGE_RECEIVED`
- `FACT_EXTRACTED`
- `FOLLOW_UP_REQUIRED`
- `NEW_PHOTO_RECEIVED`
- `AVAILABILITY_CONFIRMED`
- `USER_REVIEW_REQUIRED`

## Implementation Plan

### Week 1: CSV, Search, and 50 / 50 UI

- Define CSV schema.
- Import 50 listings.
- Implement `Listing`, `Contact`, and `ConsentRecord`.
- Add data validation logs.
- Implement requirement parsing.
- Handle min rent vs max budget correctly.
- Ask for missing maximum budget.
- Build CSV adapter, normalizer, deduplicator, hard filter, and ranker.
- Build the 50 / 50 frontend with chat, workspace, cards, photos, links, price, deposit, location, and activity timeline.

Week 1 exit condition:

```text
User message
  -> policy extraction
  -> 50 CSV listings filtering
  -> right-side cards with photos, links, price, deposit, and location
```

### Week 2: Outreach and Reply Updates

- Build question builder.
- Exclude already-known CSV facts from questions.
- Add the 8 living-condition question template.
- Implement WhatsApp Business API adapter.
- Store message delivery state.
- Receive webhook replies.
- Deduplicate messages.
- Extract `LivingConditionFact` records from replies.
- Display confidence and source.
- Handle ambiguous replies.
- Request follow-up details.
- Support additional photo requests.
- Add simulator fallback and demo reset.

Week 2 exit condition:

```text
CSV listing
  -> authorized WhatsApp message
  -> reply webhook
  -> structured living-condition facts
  -> card update
```

### Week 3: Comparison and Demo Polish

- Add living-condition table.
- Display source, timestamp, and confidence.
- Show deposit basis and calculated amount.
- Add WhatsApp thread and contact timeline.
- Add original listing link.
- Implement information completeness score.
- Implement property fit score.
- Add filters and sorting.
- Handle user-review states.
- Handle unavailable, no-reply, follow-up, and ambiguous states.
- Add full 50-listing outreach queue view.
- Add seed CSV and seed replies.
- Add loading states, error states, and demo reset.
- Lock the presentation scenario.

## Demo Success Criteria

The demo is successful if it can answer all of these questions:

- Did the user express area, price, and living conditions in natural language?
- Did the agent ask for missing constraints such as maximum budget?
- Did the system filter the 50 approved CSV listings?
- Does the right panel show photos and original listing links?
- Are monthly rent and deposit amount shown separately?
- Can the user compare cooking, visitors, utilities, laundry, fridge, and bathroom sharing in one format?
- Is per-listing outreach progress visible?
- Are answer source and verification time visible?
- Can the system ask follow-up questions for incomplete or ambiguous replies?
- Does the demo communicate information gathering and comparison value without price negotiation?
