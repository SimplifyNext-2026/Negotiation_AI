# SQLite Restart Persistence — Acceptance Record

Manual acceptance record for issue #26: proving the demo survives a real backend
shutdown and restart against the same SQLite file, and reconstructs in the frontend.

- **Validated:** 2026-09-02
- **Result:** all acceptance criteria pass; 9/9 scripted checks pass under both
  `SIGTERM` and `SIGKILL`; 178 backend tests and 8 Playwright tests pass

## Why the existing tests were not enough

`test_all_mvp_state_survives_store_reinstantiation` re-instantiates `SQLiteStore`
**inside the same process**. That proves the schema round-trips, not that a judge can
kill the backend and get the demo back. This record covers the real thing: a separate
OS process, a released port, and a browser reload.

## Running the acceptance test

```bash
npm run verify:restart                  # graceful SIGTERM
npm run verify:restart -- --signal kill # SIGKILL, also proves WAL recovery
```

`scripts/verify_restart_persistence.py` builds real state through the API (seed →
search → outreach → inbound reply → follow-up), stops the backend process, waits for the
port to be released, starts a **new** process against the same `DATABASE_PATH`, and
compares a full snapshot before and after. It runs against a temporary database with
`ANTHROPIC_API_KEY` blanked, so it never touches demo data and never spends credits.

Critically, it also issues `POST /api/imports/seed` after the restart, because that is
what the browser does on every page load. Recovery has to survive that call.

## Scripted results — 2026-09-02

9/9 checks passed under both stop signals:

| Check | Result |
| --- | --- |
| Search policy survives | PASS |
| Session listings survive | PASS |
| Listing card state survives | PASS |
| Outreach and messages survive | PASS |
| Message ids survive | PASS |
| Extracted facts survive | PASS |
| Fact source links survive | PASS |
| Follow-up state survives | PASS |
| No reseeding was required | PASS |

## Manual frontend pass — 2026-09-02

Backend on `:8000` against a fixed `DATABASE_PATH`, frontend dev server on `:3000`,
driven in a real Chromium browser.

1. Searched `Clementi under S$1,400 with cooking allowed` → 26 listings matched.
2. **Contact top 5** → 5 outreach records, then **Apply demo replies**.
3. Pre-restart database: 50 listings, 5 outreach, 6 messages, 3 fact groups, 1 policy.
4. `SIGTERM` to the backend; waited for port 8000 to be released.
5. Restarted against the same file; reloaded the browser.

After the reload:

- Same session id (`SESSION_058d5418…`) — recovered from `localStorage`.
- 26 listings restored, not the unfiltered 50-listing import.
- "Restored your previous search" notice shown.
- Realtime indicator back to **Live** — SSE reconnected on its own.
- Card fully reconstructed: `Contact: Information complete; 8/8 confirmed`, with cooking,
  visitors, utility, laundry, fridge, bathroom, photos and contact all populated.
- Contact Timeline intact (`INITIAL_OUTREACH` outbound → `REPLY` inbound), and all six
  extracted facts still linked to their source message `MSG_002`.
- No reseeding, no database edits.

**By design, the chat transcript does not come back.** It is React state only and no
server-side chat history exists; the restored-session notice covers the seam. The issue's
acceptance criteria do not require transcript restoration.

## Defects found and fixed

**1. A plausible reply crashed reply ingestion (500).**
`reply_extractor._number_after` captured amounts with `([\d,]+)`, which matches a bare
comma. The text *"Utilities are separate, and the deposit is two months."* made it call
`int("")`, raising `ValueError` out of `POST /api/outreach/demo-reply`. All four amount
captures now require a leading digit (`(\d[\d,]*)`). The same message now correctly
extracts `UTILITY_FEE=separate` and `DEPOSIT_AMOUNT=2500`. This was blocking the
acceptance test — it is also a live-demo crash, and it would have hit issue #27.

**2. The frontend discarded its session on every load.**
`frontend/app/page.tsx` generated a fresh `SESSION_<uuid>` in a mount effect and never
stored it, so after a restart the persisted `search_policies` row was orphaned: the policy
survived in the database but the UI fell back to the unfiltered import. The session id now
lives in `localStorage`, and on load the app asks the new
`GET /api/chat/sessions/{session_id}` whether that session has stored requirements. The
endpoint exists because an empty listing array cannot distinguish "matched nothing" from
"never searched", and only the latter should fall back to the unfiltered view. **Reset
demo** still issues a fresh session id.

**3. `/api/imports/seed` was documented as idempotent but was not.**
It reimported on every call, rewriting the listings, contacts, consents, raw-row and
validation-error tables on each page load. `seed_listings_if_needed` now summarises the
existing import instead. To be accurate: this was **not** causing an acceptance failure —
`status_label` derives from the outreach record and `answer_progress` from facts, both of
which the reimport left alone, and listings were already `VALIDATED` before and after. The
fix removes a needless four-table rewrite per page load and makes the contract honest.

## Test parallelism

The Playwright suite now runs with `workers: 1`. Every spec shares one backend and one
SQLite database, and some specs reset the demo, so running files across workers let them
wipe state out from under each other. That race pre-dated this issue; adding a second
reset-using spec made it reliable enough to catch.

## Notes for later issues

- A search shows the top 5 candidates, while a restored session (like any realtime
  refresh) shows the whole matched set. Consistent with existing behaviour, but worth
  deciding deliberately in #28/#30.
- Chat transcript restoration would need server-side chat history. Worth considering for
  #30 if judges are expected to reload mid-demo.

## Re-running before a demo

```bash
npm run verify:restart                  # 9 checks, no credits spent
npm run verify:restart -- --signal kill # hard-kill WAL recovery
npm test                                # 178 backend tests
npm run test:ui                         # 8 Playwright tests, includes session restore
```
