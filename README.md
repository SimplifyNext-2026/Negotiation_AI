# Agentic Property Negotiation Platform

This MVP uses a deterministic local messaging simulator.

The simulator makes the hackathon demo reliable: no external messaging dependency, no external broker accounts or messaging credentials, deterministic scenario testing, and a focus on the Agentic AI negotiation workflow. All broker names and properties in the negotiation scenarios are synthetic.

## Run locally

Use Python 3.12+ and Node.js 20+. From the repository root:

Windows PowerShell:

```powershell
py -3 -m venv .venv
npm run setup:backend
npm ci
Copy-Item .env.example .env
Copy-Item frontend/.env.example frontend/.env.local
npm run dev
```

macOS/Linux:

```bash
python3 -m venv .venv
npm run setup:backend
npm ci
cp .env.example .env
cp frontend/.env.example frontend/.env.local
npm run dev
```

Dependency installation needs package access once. After installation, the demo runs offline. The original listing photos are bundled locally under `frontend/public/listing-photos/`. Open **http://127.0.0.1:3000**. The backend is **http://127.0.0.1:8000**, with API documentation at `/docs`.

To run separately:

The `.env` files are optional because the local defaults use ports 8000 and
3000, but copying the examples makes the proxy and offline Claude fallback
explicit. An empty environment key overrides a locally configured LLM key.
The npm Python commands select the Windows or POSIX interpreter inside `.venv`.
Follow [the canonical judging guide](docs/simulator-validation.md) for the complete
two-run scenario, expected outputs, timing, and recovery steps.

The copied local files keep FastAPI on `127.0.0.1:8000` and point the Next.js
same-origin `/api` proxy at it. If the frontend reports `ECONNREFUSED 127.0.0.1:8000`,
the backend did not start; create `.venv`, run `npm run setup:backend`, and then
restart `npm run dev` from the repository root.

```bash
# Terminal 1 — backend
npm run dev:backend

# Terminal 2 — frontend
npm run dev:frontend
```

Search in chat first, for example:

> Find me a furnished room in Clementi under S$3,500 per month.

Click **Run negotiation demo** to negotiate the top five chat results (or all results when fewer than five match). The panel previews those listings and uses their actual titles, contacts, asking rents, and availability. It preserves your search filters. You can also say “Negotiate these top 5 choices” in chat.

After all selected negotiations finish, **Compare all 5 listings** appears above the broker conversations (with the actual count for shorter shortlists). Approval pauses remain unfinished until resolved. The comparison includes rejected, failed and round-limit outcomes as well as non-binding opportunities. It shows rent, sourced utility fees or estimates, total monthly cost, requested versus offered lease and move-in terms, unresolved conditions, and a reason for every rank. Unknown utilities remain unknown; totals exclude deposits and one-off fees. Confirmed opportunities rank first, followed by term compatibility, known total cost, lower cost, fewer unresolved conditions and MRT walking time. The negotiated shortlist persists across reloads and search changes; starting another shortlist replaces the comparison. New utility facts refresh the comparison without rerunning negotiations.

Opening offers default to about 10% below each asking rent, rounded down to $25 steps. Explicit starting offers in negotiation chat are respected up to the listing's asking price. The maximum is always capped by both your budget and asking rent. Lease and move-in conditions require approval unless explicitly authorized; opportunities remain non-binding.

Each selected listing gets local price, move-in, lease, or firm-owner behavior. Five conversation voices vary formality, brevity, abbreviations, and follow-up wording, and stay consistent through reloads. These are deterministic simulations, not real listing-agent responses. The four P01–P04 fixtures remain available to automated scenario tests; starting the demo does not add them to search results.

## Messaging architecture

```text
Requirement parser → Property search/filter/ranker → NegotiationSession
  → Negotiation Agent → ProposedAction → Guardrails → Message Renderer
  → MessagingAdapter → SimulatedWhatsAppAdapter → BrokerSimulator
  → persisted delayed reply → Offer Interpreter → Negotiation Agent → repeat
  → DEAL_FOUND / REJECTED / USER_ESCALATION / MAX_NEGOTIATION_ROUNDS
```

`MessagingAdapter` accepts local conversation/contact IDs and exposes `send_message()` and nonblocking `receive_message()`. Its only implementation is `SimulatedWhatsAppAdapter`. The generic architecture allows a future authorized messaging integration to be added without changing the negotiation core.

Broker behavior is derived from each selected listing in `backend/app/simulator/broker.py`; `backend/data/brokers.json` supplies explicit test scenarios. The engine never reads scenario configuration. A persisted queue holds replies until their configured due time; no request sleeps waiting for a broker. A single local worker advances waiting sessions. There is no external messaging API, inbound callback endpoint, or provider delivery tracking.

Offer interpretation separates monthly rent from utilities, deposits and other fees, and supports `$`, `S$`, and `SGD` amounts, including whole-dollar decimal and `k` notation. Negated or hypothetical agreement does not confirm a deal. Missing or conflicting rent, unsupported rates, and ambiguous or invalid dates trigger a clarification question before another counteroffer is chosen. Clarification questions use the persisted messaging queue, count toward the round limit, and do not count as repeated monetary offers. The parser is conservative and deterministic; it does not provide unrestricted natural-language understanding.

SQLite stores conversations/messages, interpreted offers, negotiation sessions, actions, guardrail decisions, deals, broker round state, and pending replies. Taking in a broker reply and sending the counter it prompts are two transactions, because choosing the counter may call a language model and a transaction holds a process-wide lock for its whole body. Between the two the session sits in `ACTIVE`, meaning the reply is understood and the counter is still owed; the worker picks that up on its next tick, so a crash in the gap resumes rather than stalling. Every other negotiation step is one transaction. Restarting against the same database resumes waiting conversations and preserves approval pauses. SSE events drive live activity; the UI also refreshes persisted snapshots to recover after disconnection.

### Who chooses the counteroffer

With `ANTHROPIC_API_KEY` set, Claude picks each counterproposal. It is briefed with the rent ceiling, the authority the user granted, the broker's latest position, the confirmed facts about the room, the thread so far, and the prices the user's other negotiations have secured. That last item is the leverage a rule cannot use: five listings are negotiated at once, and a cheaper price already agreed elsewhere is a reason to concede less here.

The same rent is never proposed more than twice. A broker who has refused a price twice has answered the question, so instead of spending the remaining rounds repeating it, the agent takes their standing price as final. That settlement is a proposal like any other: it passes `validate_action`, so a final price above the user's ceiling pauses for approval rather than closing a deal.

Claude proposes; it does not decide. Every proposal goes through the same `validate_action` guardrail as before, so an offer above the ceiling, or one that changes lease or move-in without authority, pauses for user approval instead of being sent. Each guardrail row records which strategy produced the action.

Without an API key, or if a call fails, the deterministic counter in `negotiation/agent.py` takes over and the demo runs offline exactly as before. Opening offers are always deterministic; only counters consult a model.

Chat requirement parsing (`ANTHROPIC_MODEL`) and negotiation counteroffers (`ANTHROPIC_STRATEGY_MODEL`) both default to `claude-haiku-4-5-20251001`. The two settings can be overridden independently. Restart the backend after changing `.env` so cached providers pick up the new models. The worker advances conversations on a thread pool: the shortlist is negotiated in parallel, so one round costs one model call's wait rather than one per listing. `run_worker` hands each tick to a thread so a decision never blocks the event loop serving HTTP.

The pre-existing repository implemented search, outreach and fact extraction, with negotiation permissions modeled but no executable negotiation agent, guardrails, state machine or comparator. This refactor preserves those existing workflows and adds the missing channel-independent negotiation modules under `backend/app/negotiation/`. Requirement parsing gained support for the `2BR` abbreviation. No simulator-specific decision branch was added to the agent.

## Configuration

- `SIMULATOR_RESPONSE_DELAY_MS=1000`: override every broker's delay. Set `0` for tests. Omit to use per-broker delays of 500–2050 ms.
- `MAX_NEGOTIATION_ROUNDS=5`: hard upper bound on outbound negotiation proposals, including the initial inquiry.
- `DATABASE_PATH`: optional SQLite path; default `data/negotiation_ai.sqlite3`.
- The frontend sends `/api` requests through its own origin, so alternate ports and embedded previews work. It proxies them to `http://127.0.0.1:8000`; set `BACKEND_URL` in `frontend/.env.local` to change that address. `NEXT_PUBLIC_API_BASE` remains an optional direct API-origin override.

Keep `ANTHROPIC_API_KEY` empty for offline use: chat and counteroffers then use deterministic rules. A configured key enables the optional LLM parser and counteroffer strategy; broker replies remain local. `httpx` remains required by those existing adapters and API tests. No messaging SDK is installed.

## Reset demo

Click **Reset demo (demo only)** or run:

```bash
curl -X POST http://127.0.0.1:8000/api/simulator/reset
```

Reset clears searches, conversations, facts, outreach, offers, negotiation sessions, broker queues/states, audit records and deals, and reloads the original 50-listing seed. The UI reset also starts a new browser session. If resetting through curl, reload the browser to refresh the search workspace.

## API controls

- `POST /api/negotiations/start`: `{ "session_id": "DEMO", "message": "..." }`; parse, shortlist and start up to five conversations.
- `POST /api/negotiations/shortlist`: `{ "session_id": "DEMO", "listing_ids": ["CSV_004", "..."] }`; start the current chat top five without rerunning or replacing the search. Stale or incomplete shortlists are rejected.
- `GET /api/negotiations/sessions/{session_id}`: conversations, ranked deals and activity.
- `GET /api/negotiations/conversations/{conversation_id}/messages`: that conversation's messages.
- `POST /api/negotiations/conversations/{conversation_id}/approval`: `{ "decision": "allow_lease" }`, `keep_lease`, `allow_move_in`, or `reject`.
- `GET /api/simulator/status`: scenarios, pending reply count and demo status.
- `POST /api/simulator/reset`: restore the seed state.

For explicit terms on an imported listing, use `POST /api/negotiations/sessions`:

```json
{
  "session_id": "CUSTOM_DEMO",
  "listing_ids": ["CSV_001"],
  "terms": {
    "max_rent": 1250,
    "initial_rent": 1100,
    "lease_months": 12,
    "move_in": "Sep 1",
    "authority": { "rent": true, "lease_term": false, "move_in": false }
  }
}
```

Repeated starts for the same user session/listing reuse the existing conversation. Use reset or a new session ID for a fresh run.

When a broker says utilities are separate or leaves the utility amount unclear, the agent automatically asks for an estimated monthly amount and billing basis. The question and reply appear in the listing conversation; negotiation threads also show linked utility clarifications. The simulator supplies a synthetic S$80/month estimate, displayed as an estimate with its source message. One automatic attempt is made per enquiry, subject to the existing contact consent check; unresolved answers remain available for review. Pending questions survive restart and duplicate incoming messages do not send another question.

To try it locally, open West Coast Common Room, then use **Apply demo replies**. Its “utilities are separate” response triggers the question automatically, and the card updates without an approval click.

Information-only outreach also receives queued replies automatically through the
same messaging adapter and worker. Repeated starts reuse its persisted state
until reset. **Apply demo replies** is an optional fixture shortcut, not required
for the canonical flow; it replaces any pending information reply and does not
duplicate a fixture already received. **Prepare follow-up** creates a review
draft, not another sent message. Automatic utility clarification is separate.

## Tests

```bash
npm test
npm run test:frontend
# Install Chromium once if needed:
npm --prefix frontend exec playwright install chromium
npm run test:ui
npm --prefix frontend run build
npm run verify:restart
```

## AWS judging environment

The low-cost AWS architecture, bootstrap, secret configuration, deployment,
verification, rollback, and removal procedures are documented in
[docs/aws-deployment.md](docs/aws-deployment.md). The deployment keeps the
browser and API on one HTTPS origin and persists SQLite in a Docker volume.

The backend suite uses an isolated temporary database and zero simulated delay. Simulator tests cover send/receive, all four personalities, multi-round pricing, escalation and all approval choices, rejection, maximum rounds, guardrails, concurrent duplicate requests, restart persistence, rollback/retry, ranking and reset. Browser tests include the complete demo with external requests blocked.

Run one backend worker for this local MVP. SQLite and process-local events are designed for the local demo, not a distributed deployment.
