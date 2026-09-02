# WhatsApp Live Validation

This is a controlled, local-only procedure for proving one WhatsApp Cloud API
cycle. It is not a production deployment guide. The application still sends
free-form text only, so confirm that Meta permits the outbound message in the
current customer-service window before continuing. Template initiation is out
of scope for this phase.

## Prerequisites

- A Meta app and test sending number configured for WhatsApp Cloud API.
- One self-consented recipient registered for the test.
- One approved listing ID selected for the validation.
- A supported Graph API version and a temporary HTTPS webhook URL.
- A fresh local SQLite database dedicated to this validation.
- The automated test suite passing while simulator mode is forced.

## Environment and secrets

Load values through local process environment or an ignored `.env` file. Use
placeholders below; never paste real values into tracked files, issue comments,
screenshots, or command transcripts.

```text
DATABASE_PATH=<ABSOLUTE_LOCAL_TEST_DATABASE_PATH>
MESSAGING_MODE=whatsapp_cloud
WHATSAPP_ACCESS_TOKEN=<ACCESS_TOKEN>
WHATSAPP_PHONE_NUMBER_ID=<PHONE_NUMBER_ID>
WHATSAPP_GRAPH_API_VERSION=<SUPPORTED_VERSION>
WHATSAPP_VERIFY_TOKEN=<VERIFY_TOKEN>
WHATSAPP_APP_SECRET=<APP_SECRET>
WHATSAPP_LIVE_TEST_MODE=false
WHATSAPP_LIVE_TEST_LISTING_ID=<ONE_LISTING_ID>
WHATSAPP_LIVE_TEST_RECIPIENT=<E.164_TEST_RECIPIENT>
```

Keep `WHATSAPP_LIVE_TEST_MODE=false` until every prerequisite and value has
been checked. The recipient is sensitive and must never be echoed or logged.

## Prepare ignored local test data

With the listing ID and recipient set locally, run:

```bash
python scripts/prepare_whatsapp_live_test.py
```

The script copies only the selected approved row to the Git-ignored file
`data/local/whatsapp_live_test.csv`, substitutes the environment recipient,
and records `self-consent-whatsapp-live-validation` with a fresh capture time.
It does not print the number.

Import that local file through `POST /api/imports/listings` using the filename
`local/whatsapp_live_test.csv` and a non-secret permission reference. Confirm
that exactly one listing and one consent record were imported.

```bash
curl --fail-with-body -X POST http://127.0.0.1:8000/api/imports/listings \
  -H "Content-Type: application/json" \
  -d '{"file_name":"local/whatsapp_live_test.csv","source_type":"COMPANY_APPROVED_CSV","permission_reference":"self-consent-live-validation"}'
```

## Webhook setup

Open three Windows PowerShell terminals. Start one backend process bound to
loopback and disable access logging so the Meta verification query cannot
expose the verify token:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

In the second terminal, start the silent webhook-only proxy. It listens only on
`127.0.0.1:8001` and rejects every route except the exact WhatsApp webhook:

```powershell
.\.venv\Scripts\python.exe scripts\whatsapp_webhook_proxy.py
```

In the third terminal, tunnel the proxy port—not backend port 8000:

```powershell
cloudflared tunnel --url http://127.0.0.1:8001
```

Use `<CLOUDFLARED_HTTPS_URL>/webhooks/whatsapp` as Meta's callback URL. Do not
tunnel port 8000 and do not expose `/api/outreach/start`. Register the callback,
complete the verification challenge, and subscribe to message events. Keep one
backend process because SSE is process-local.

## One outbound and one inbound reply

1. Open the frontend and confirm its realtime indicator is Live.
2. Recheck the selected listing, self-consent evidence, recipient allowlist,
   Meta messaging window, and local database path.
3. Set `WHATSAPP_LIVE_TEST_MODE=true` and restart the backend.
4. From the same computer, call loopback `POST /api/outreach/start` once with
   exactly the configured listing ID and channel `WHATSAPP`.
5. Confirm one `ACCEPTED` outbound message and then its delivery callback.
6. Reply once from the configured device with controlled living-condition
   facts, such as cooking, visitors, utilities, or laundry information.
7. Confirm that only the selected listing's conversation, facts, status, and
   frontend card changed.

```bash
curl --fail-with-body -X POST http://127.0.0.1:8000/api/outreach/start \
  -H "Content-Type: application/json" \
  -d '{"session_id":"<LOCAL_SESSION_ID>","listing_ids":["<ONE_LISTING_ID>"],"channel":"WHATSAPP"}'
```

Do not retry an uncertain send. Repeated calls are intentionally suppressed by
the existing persisted outreach state.

## Evidence checklist

Record only redacted evidence:

- one selected listing ID and one outbound provider message ID;
- `OUTREACH_STARTED` and `MESSAGE_SENT` SSE events;
- `MESSAGE_DELIVERY_UPDATED` with the expected status;
- one `MESSAGE_RECEIVED` and the expected `FACT_EXTRACTED` events;
- updated conversation, living-condition table, and listing status;
- no phone number, token, secret, or raw webhook body in logs or screenshots.

## Phase 1 validation result

Validation was stopped after the controlled live attempt. The result is partial
and must not be represented as a complete WhatsApp end-to-end pass.

Confirmed:

- One allowlisted, self-consented outbound message was accepted by Meta and
  received by the intended test device.
- The configured sender Phone Number ID belongs to the configured WhatsApp
  Business Account (WABA).
- The app is subscribed to that WABA. An idempotent subscription refresh and
  its follow-up verification both succeeded.
- Replies were visible in Meta's messages event console.
- The webhook callback verification GET reached the active temporary tunnel.
- A correctly signed synthetic POST traversed the webhook-only proxy and was
  accepted by the backend with HTTP 200.
- Local proxy, signature-validation, parsing, routing, persistence, and
  deduplication tests passed.

Blocked externally:

- Meta did not deliver a webhook POST for the real inbound replies to the
  active callback. The tunnel recorded only the successful verification GET.
- Consequently, no real inbound webhook receipt, inbound message, extracted
  fact, delivery update, or corresponding realtime/frontend update was
  observed.
- The global effective callback could not be confirmed through the authorized
  read-only Graph API check because Meta required an app-level credential that
  was not accepted. No callback mismatch was proven and no callback override
  was created.

Issue #27 therefore demonstrates the guarded real outbound path and the local
inbound pipeline, but **does not demonstrate real Meta-to-application inbound
delivery**. Do not perform further live attempts for this validation. Resume
only under a separately approved diagnostic plan after the Meta webhook
delivery association is resolved.

## Duplicate replay and restart

Use only a trusted local/tunnel replay facility that preserves the exact raw
request body and `X-Hub-Signature-256` header without logging either. Replay
the delivery callback and inbound reply once. Confirm duplicate counts increase
while conversation messages, facts, delivery state, and SSE events do not
duplicate.

Restart the backend against the same `DATABASE_PATH`, replay the same callbacks,
and confirm they remain duplicates. Delete any temporary request capture as
soon as this check is complete.

## Cleanup and rollback

1. Set `WHATSAPP_LIVE_TEST_MODE=false`, then restore
   `MESSAGING_MODE=simulator` and restart the backend.
2. Stop the HTTPS tunnel and remove the temporary callback if applicable.
3. Delete `data/local/whatsapp_live_test.csv`, temporary webhook captures, and
   the dedicated SQLite database after approved evidence has been retained.
4. Remove the recipient and secrets from local environment storage.
5. Revoke or rotate the access token and other temporary Meta credentials.
6. Before any commit, verify that Git does not contain the generated CSV,
   database, logs, phone number, or secrets.
