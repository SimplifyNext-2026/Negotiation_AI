# Canonical simulator judging run — Issues #27 and #28

All listings, contact identities, broker responses and negotiated opportunities
in this scenario are synthetic. Bundled room photographs are illustrative, not
evidence of a real property. No external messaging service is involved.

## Prepare once

Use Python 3.12+ and Node.js 20+. Install dependencies before going offline.
From the repository root in Windows PowerShell:

```powershell
# Only when the virtual environment does not already exist:
py -3 -m venv .venv
npm run setup:backend
npm ci
npm --prefix frontend exec playwright install chromium
```

On macOS/Linux, create the environment with `python3 -m venv .venv`; the same npm
commands select `.venv/bin/python` there and `.venv/Scripts/python.exe` on Windows.
Do not copy data from an older integration database.

## Start an offline run

In PowerShell, set only process-local variables (no `.env` file is required):

```powershell
$env:ANTHROPIC_API_KEY = ""
$env:DATABASE_PATH = "data/simulator-judging.sqlite3"
$env:SIMULATOR_RESPONSE_DELAY_MS = "1000"
$env:MAX_NEGOTIATION_ROUNDS = "5"
npm run dev
```

For macOS/Linux use `export NAME=value` for the same settings. An explicitly
empty LLM key overrides local file settings. Leave it empty for deterministic
chat and counteroffers. The database is ignored; never stage it. Run only one
backend worker and bind both services to loopback. Open http://127.0.0.1:3000.

## One canonical scenario

Do these steps in order. Do not use **Apply demo replies** in this scenario.
It is a separate fixture shortcut, not the automatic adapter/worker cycle.

1. Click **Reset demo (demo only)**. Wait for the completion notice, **50 approved
   listings**, and **Live**. This resets the database and browser session, restores
   50 synthetic listing/contact/consent rows, and clears messages, facts, drafts,
   pending replies, searches, negotiations, offers, actions, approvals and deals.
2. Send `Find rooms near Clementi above S$1,000` in chat. The app must ask
   `The maximum monthly rent is missing. What is your upper budget?`
3. Send `S$1,400`. Expect **25 approved listings match** and five ranked cards.
4. Open **Clementi Common Room** (CSV_001), then **Contact selected**. Wait for
   the automatic reply. **Living Conditions** gains eight extracted fields:
   cooking, visitors, utilities, laundry, fridge, shared bathroom, deposit and
   additional-photo status. Utilities are a synthetic S$80 monthly estimate.
   Each extracted fact has a source-message reference. **Contact Timeline**
   shows one outbound and one inbound message with **Facts extracted**; **Messages**
   shows the corresponding synthetic conversation. No reload is needed.
5. Open **Clementi New Town Room** (CSV_003), then **Contact selected**. Its
   automatic reply says visitors require approval. **Follow-up required** and
   **Prepare follow-up** appear. Click **Prepare follow-up** to display a draft.
   This is a review draft, not a sent message or a claim that ambiguity is resolved.
6. Return to **All** if needed. Incoming facts update the ranking automatically.
   Click **Run negotiation demo** for the displayed top five. Watch messages,
   rounds, policy checks and activity. Approve the displayed move-in change for
   Clementi Avenue Room when the engine pauses for approval. Never grant authority
   blindly in a real application; this is a fixed synthetic demonstration.
7. Wait for **Compare all 5 listings**. Expected outcome:

   | Comparison rank | Synthetic listing | Result | Rounds | Monthly rent |
   | --- | --- | --- | --- | --- |
   | 1 | CSV_001 — Clementi Common Room | Non-binding opportunity | 4 | S$1,200 |
   | 2 | CSV_030 — Clementi Point Room | Non-binding opportunity | 3 | S$1,225 |
   | 3 | CSV_047 — Clementi Central Room | Non-binding opportunity | 3 | S$1,275 |
   | 4 | CSV_004 — Clementi Avenue Room | Non-binding opportunity after approval | 2 | S$1,325 |
   | 5 | CSV_003 — Clementi New Town Room | Rejected | 3 | S$1,180 asking only |

   Only CSV_001 has a known estimated total: **S$1,280/month** including the
   S$80 utility estimate. Unknown utilities on the others stay unknown, not zero.
   Deposits and one-off fees are excluded. Unconfirmed move-in/lease conditions
   remain visible. Comparison reasons explain every rank.
8. Click **Reset demo**, then repeat steps 2–7. Both runs must have the same
   clarification, eight fact fields, two-message CSV_001 timeline, visitor
   follow-up, one approval pause and final comparison. Generated local IDs and
   timestamps vary; semantic outcomes do not. No database editing is required.

## Timing and recovery

Allow roughly 1–3 seconds per simulated response with the settings above, and
up to 15 seconds for cold development-server renders. Budget 2–3 minutes for
the complete operator demonstration including inspection and approval. The
automated two-run flow uses zero configured delay and waits for observable state,
not fixed sleeps. Approval pauses wait indefinitely for the operator.

- **Reconnecting/Offline:** check the two local servers; the stream reconnects
  automatically. Reload recovers the persisted session and negotiations. If a
  service error appears, follow **Start the app with npm run dev**, then **Retry
  connection**. Do not improvise database edits or call external services.
- A duplicate **Contact selected** reuses the existing outreach and does not send
  another message. For a genuinely new demonstration, use **Reset demo**.
- If search requirements change during a negotiation start, a stale shortlist is
  rejected. Rerun the search and inspect the displayed shortlist before starting.
- Stop and start the backend with the same `DATABASE_PATH` to recover pending
  replies, completed messages and approval pauses. A reset deliberately clears
  these; it is not a restart. The app uses SQLite and a process-local worker/SSE
  bus, not a distributed scheduler or durable event replay log.
- To show the separate automatic utility clarification, use the existing focused
  utility browser test, not an extra branch of the canonical judging scenario.

## Repeatable checks

Stop manual development servers before running Playwright (it owns ports 8000
and 3000 and refuses to reuse an existing server). Commands from the root:

```powershell
.\.venv\Scripts\python.exe -B -m pytest backend/tests -q
npm run test:frontend
npm run test:ui
npm --prefix frontend run build
.\.venv\Scripts\python.exe -B scripts\verify_restart_persistence.py
npm run verify:restart
git diff --check
```

`frontend/tests/canonical-simulator.spec.ts` runs the entire scenario twice from
separate clean resets, blocks all non-loopback browser traffic, verifies six SSE
event types, source linkage, follow-up, approval and exact semantic comparison
equality. Tests explicitly blank the LLM key and use isolated databases.
`test_simulator_outreach_cycle.py` covers concurrent duplicate starts, automatic
reply consumption, duplicate fixtures, persisted pending replies and reset.
The restart harness creates its own temporary database, stops its backend
process, starts a new one, and checks nine persisted-state invariants. On Windows,
termination is abrupt; on POSIX the default terminate sends SIGTERM. `--signal
kill` uses a hard stop. Its long reply delay keeps a deliberate pending fixture
under harness control; it does not alter application defaults.

## Validation record — 2026-09-06

On Windows with the existing Python 3.14.5 environment and Chromium:

- Full backend suite: **316 passed**.
- Focused simulator/outreach/persistence/realtime/reset/follow-up/negotiation/demo
  and runner suites: **111 passed**.
- Complete Playwright suite: **12 passed**, including both clean canonical runs.
- Both runs: eight CSV_001 facts, two timeline messages, visitor follow-up,
  one approval, four opportunities and one rejection, with the comparison above.
  The complete comparison text and terminal rounds matched between runs.
- All six expected SSE event types observed; no non-loopback browser requests
  were attempted. The browser route guard would abort any such request.
- Frontend UTF-8/TypeScript checks and production build: passed.
- Separate-process restart harness, including invocation through the npm Python
  runner: **9/9 checks passed**, temporary database cleanup succeeded.
- Existing Python deprecation warnings and Next.js's nested-worktree root
  inference warning remain; neither failed validation.

## Limits

This validates the revised simulator scope only. Optional LLM calls are not part
of the offline evidence. No external provider delivery is claimed. Local API
controls lack authentication and reset affects the shared demo database; do not
expose this application publicly. See [operating notes](production-readiness.md).
