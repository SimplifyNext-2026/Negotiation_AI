# Production Deployment Readiness

This checklist is the go/no-go review for operating the rental finder with real
listing data or real WhatsApp traffic. It is not a claim that the repository is
production-ready as cloned. Every unchecked item that applies to a deployment
must have an owner, evidence, and approval before real operation.

## Current Implementation Review

| Area | Current behavior | Required before real operation |
| --- | --- | --- |
| Authentication and authorization | The FastAPI routes do not authenticate users or operators. | Put the API behind authenticated access control and authorize import, outreach, follow-up, and administrative actions separately. |
| CORS | `backend/app/main.py` allows only localhost development origins, with credentials and all methods/headers enabled. | Replace the hard-coded list with the exact deployed frontend origin and narrow methods and headers. CORS is not an authentication control. |
| Persistence | Domain state is stored in one local SQLite file using WAL mode. | Use a persistent encrypted volume and tested backups for a single-instance deployment, or migrate to a managed database before multiple replicas. |
| Realtime events | Server-sent events use a process-local, non-durable event bus. | Keep one backend process or provide a shared event broker; do not assume events survive restarts. |
| Application logging | Uvicorn access logs and selected messaging lifecycle logs exist. Application logs use identifiers and statuses, not message bodies or access tokens. | Configure structured logs, correlation IDs, redaction, centralized collection, alerting, and an approved retention period. |
| Error handling | Expected import, provider, and webhook failures return bounded HTTP errors. Webhooks enforce signature, size, and payload checks. | Add production exception reporting and correlation IDs; verify that proxy and application responses never expose stack traces, secrets, message bodies, or personal data. |
| Auditability | SQLite stores import records, raw rows, validation errors, consent snapshots, outreach, messages, facts, search policies, and webhook receipt statuses. | Add an append-only audit trail with actor identity, action, target, timestamp, outcome, and policy/consent reference. The current mutable tables and process-local events are not an audit log. |
| Consent | Outreach requires an `AUTHORIZED` WhatsApp consent with `RENTAL_INFORMATION_INQUIRY` scope. The CSV records source, reference, and capture time. | Verify authorization evidence before import. Expiry is modeled but not checked against the current time; revoke or expire records upstream, or implement expiry enforcement before sending. |
| Data retention | Demo reset can clear the local database in simulator mode. There is no scheduled retention or production purge workflow. | Approve retention periods and implement deletion/export procedures for contacts, messages, facts, webhook receipts, logs, and backups. |
| Property sourcing | The runtime property adapter reads company-approved CSV data; mock search reads a packaged JSON file. No marketplace login, crawler, or page scraper exists. | Keep the adapter boundary and approved-source review in place. Reject unapproved imports and review any future property adapter as a compliance change. |
| WhatsApp | The Cloud adapter, consent gate, signed webhook validation, phone-number-ID check, delivery tracking, and persistent deduplication exist. A controlled Phase 1 test proved real outbound delivery and the local signed-webhook path, but Meta did not deliver the real inbound event to the active callback. | Resolve and independently verify the Meta webhook delivery association, then complete inbound, delivery-status, extraction, deduplication, and realtime evidence before claiming an end-to-end pass. |

## Environment Variable Reference

Set secrets through the deployment platform's secret manager. Do not commit
real values to `.env` files, images, logs, or build artifacts.

| Variable | Required when | Purpose and validation |
| --- | --- | --- |
| `NEXT_PUBLIC_API_BASE` | Deployed frontend | Public HTTPS origin of the backend API, without a trailing route. Set it before `next build`; the local fallback is `http://127.0.0.1:8000`. |
| `DATABASE_PATH` | Any durable backend deployment | Absolute path to the SQLite file on a persistent writable volume. The code default under `data/` is for local/demo use. |
| `MESSAGING_MODE` | Every explicit deployment configuration | `simulator` for local/staging safety or `whatsapp_cloud` for real sends. Unknown values fail adapter creation. |
| `WHATSAPP_ACCESS_TOKEN` | `MESSAGING_MODE=whatsapp_cloud` | Meta access token used only in the Authorization header to the Graph API. |
| `WHATSAPP_PHONE_NUMBER_ID` | Real sends and inbound webhook processing | Numeric Meta phone-number ID. Inbound payloads for other IDs are ignored. |
| `WHATSAPP_GRAPH_API_VERSION` | `MESSAGING_MODE=whatsapp_cloud` | Supported Meta Graph API version in `vNN.N` form. |
| `WHATSAPP_VERIFY_TOKEN` | WhatsApp webhook registration | High-entropy token compared during the webhook verification challenge. |
| `WHATSAPP_APP_SECRET` | WhatsApp inbound webhooks | Verifies `X-Hub-Signature-256` over the unmodified request body. |
| `ANTHROPIC_API_KEY` | Claude-backed requirement parsing | Anthropic provider credential. The deterministic approved-CSV fallback does not require it. Validate a new environment with [claude-parsing-validation.md](claude-parsing-validation.md). |
| `ANTHROPIC_MODEL` | Optional Claude override | Model identifier; defaults to `claude-sonnet-5`. Validate availability in the target account and region. |
| `ANTHROPIC_MAX_TOKENS` | Optional Claude output limit | Maximum structured-output tokens; defaults to `4096`. |
| `LISTINGS_PATH` | Optional deterministic mock-search override | Path to the packaged mock JSON dataset used by `/api/listings/search`; it does not change the approved CSV used by outreach. |

The approved outreach CSV is currently loaded from
`data/approved_listings.csv`; its directory and filename are not production
environment settings. Treat changing that source as a reviewed release change.

## Restart and Recovery

A full backend restart against the same SQLite database recovers all demo state; see
[restart-persistence-validation.md](restart-persistence-validation.md) for the acceptance
procedure, recorded results, and the `npm run verify:restart` harness. `DATABASE_PATH`
must point at persistent storage in any deployed environment, or a restart starts empty.

## Consent and Data Handling Assumptions

- Listing-data permission and permission to contact a person are separate
  approvals. A valid listing source does not imply messaging consent.
- Each contact authorization must identify its source, scope, status, capture
  time, reference, channel, and any expiry. Evidence must be retrievable outside
  this application for compliance review.
- Revoked, expired, unknown, missing, wrong-channel, or wrong-scope consent must
  block sending. The current runtime checks status, channel, and scope; the
  operator remains responsible for timely revocation/expiry until time-based
  expiry enforcement is implemented.
- Contact names and phone numbers, message bodies, extracted facts, search
  policies, and webhook identifiers are potentially personal or sensitive
  operational data. Limit access, encrypt storage and backups, and redact logs.
- Define retention by data class and jurisdiction. At minimum cover raw imports,
  contacts/consents, conversations, extracted facts, outreach state, webhook
  receipts, application logs, audit logs, and backups.
- A deletion request must cover primary storage, replicas, logs where legally
  permitted, and backup expiry. Demo reset is not a production deletion process.

## No-Scraping Guarantee

The product boundary is company-approved data only. `CompanyListingCsvAdapter`
reads a supplied CSV; the optional mock adapter reads a local JSON fixture. The
application displays approved source links but does not log into, crawl, query,
or parse PropertyGuru or any other listing marketplace. There is no marketplace
scraper in the runtime dependency graph.

Production review must reject any change that fetches listing-page content,
bypasses access controls, republishes unapproved listing data, or treats a public
URL as permission. Adding another property source requires documented data-use
permission, a reviewed adapter, provenance fields, retention rules, and tests
that preserve the approved-source boundary. Loading an approved image URL is not
authorization to fetch or ingest the linked listing page.

## Real WhatsApp Mode Checklist

- [ ] Meta Business and WhatsApp Business accounts are approved for the intended use and region.
- [ ] The sending phone-number ID belongs to the configured app and test traffic cannot use the production number.
- [ ] The access token is least-privilege, stored in a secret manager, rotated, and absent from logs.
- [ ] The Graph API version is supported and an upgrade owner/date is recorded.
- [ ] The HTTPS callback is registered as `/webhooks/whatsapp` with the production verify token.
- [ ] `WHATSAPP_APP_SECRET` signature verification is exercised through the real reverse proxy without body rewriting.
- [ ] Meta template and customer-service-window rules are reviewed; required templates are approved before initiating conversations.
- [ ] Every outreach target has current, evidenced WhatsApp consent for rental-information inquiries.
- [ ] A controlled allowlisted-number send verifies accepted, delivered, failed, duplicate, and inbound-reply behavior.
- [ ] Complete the local-only procedure in [whatsapp-live-validation.md](whatsapp-live-validation.md) without retaining recipient data or secrets.
- [ ] Provider rate limits, retry policy, incident stop switch, and spend alerts are configured.

### Issue #27 Phase 1 evidence

The controlled validation produced a partial result:

- A single self-consented outbound message was accepted and received.
- The sender belongs to the configured WABA, and the current app subscription
  to that WABA was confirmed and refreshed successfully.
- Meta displayed the real replies in its messages event console, but sent no
  webhook POST to the active temporary callback. Tunnel metrics recorded only
  the callback verification GET.
- A locally generated, correctly signed webhook POST crossed the loopback-only
  proxy and reached the backend successfully. Automated proxy, signature,
  parsing, routing, persistence, and deduplication coverage remains green.

This evidence does not satisfy the real inbound, delivery-status, fact
extraction, realtime, duplicate-replay, or restart portions of the checklist.
Treat Meta webhook delivery as an external release blocker and do not claim a
complete WhatsApp end-to-end cycle until those observations are obtained.

## Deployment Checklist

### Ownership and compliance

- [ ] Name the release owner, security owner, privacy/compliance owner, and incident contact.
- [ ] Approve the exact deployment region, subprocessors, privacy notice, and lawful data-use basis.
- [ ] Approve retention periods and deletion/export procedures with evidence of a restore and deletion rehearsal.
- [ ] Verify the approved CSV permission reference and every contact authorization record.
- [ ] Confirm the product still performs information gathering only and cannot negotiate, offer, accept, or form an agreement.
- [ ] Confirm the no-scraping boundary through code/dependency review.

### Build and supply chain

- [ ] Use Node.js 20.9 or newer and the supported Python version in pinned build images.
- [ ] Run `npm ci`; run `npm audit --audit-level=low` and review every finding.
- [ ] Run `npm run test:frontend`, `npm --prefix frontend run build`, `npm test`, and `npm run test:ui`.
- [ ] Scan the application image and Python dependencies; generate and retain an SBOM.
- [ ] Record the Git commit, dependency lockfiles, build provenance, approvals, and artifact digest.

### Configuration and secrets

- [ ] Set `NEXT_PUBLIC_API_BASE` to the production HTTPS API origin before building the frontend.
- [ ] Set `DATABASE_PATH` to persistent encrypted storage and verify directory ownership and free-space alerts.
- [ ] Set an explicit `MESSAGING_MODE`; use `simulator` until the real-send gate is approved.
- [ ] Load provider secrets from a secret manager and verify rotation/revocation procedures.
- [ ] Ensure `.env`, SQLite, CSV, logs, traces, and backups are excluded from public artifacts.

### Network and application security

- [ ] Terminate TLS at a trusted proxy and redirect HTTP to HTTPS.
- [ ] Add authentication and role-based authorization for all non-health routes.
- [ ] Replace the localhost CORS configuration with exact frontend origins and narrow allowed methods/headers.
- [ ] Apply request-size limits and rate limits at the proxy/API, including stricter limits for imports, chat, outreach, and webhooks.
- [ ] Restrict import sources to reviewed files and authorized operators.
- [ ] Disable or isolate simulator/demo controls in real environments; verify `/api/imports/demo-reset` remains unavailable outside simulator mode.
- [ ] Run dependency, secret, and application security scans and resolve or formally accept findings.

### Persistence, audit, and observability

- [ ] Choose and document single-instance SQLite or migrate to a multi-instance-safe database.
- [ ] Test backup, restore, corruption detection, disk-full behavior, and rollback against a staging copy.
- [ ] Implement the append-only audit trail and verify actor/action/outcome queries.
- [ ] Configure structured redacted logs, request correlation IDs, metrics, traces, dashboards, and alerts.
- [ ] Alert on provider failures, webhook signature failures, unroutable messages, database errors, queue age, and elevated 4xx/5xx rates.
- [ ] Verify logs and error reporting contain no tokens, phone numbers, message bodies, raw webhook payloads, or unnecessary personal data.
- [ ] Account for the process-local event bus in replica count and restart behavior.

### Release and operations

- [ ] Deploy to staging with production-shaped configuration but simulator messaging.
- [ ] Verify `/health`, CSV import, search, consent blocking, outreach simulation, replies, facts, conversations, realtime updates, and demo reset.
- [ ] Complete the controlled WhatsApp test only after the real-mode checklist is approved.
- [ ] Document rollback triggers; retain the previous artifact and a compatible database backup.
- [ ] Verify on-call runbooks for provider outage, leaked secret, mistaken outreach, consent revocation, data request, and database recovery.
- [ ] Record final go/no-go approval and schedule the first post-release review.
