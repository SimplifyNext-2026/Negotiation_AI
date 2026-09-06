# Local demo operating notes

This application is a development and demonstration MVP with simulated broker messaging. It has no external messaging integration.

Run the backend on loopback with one worker. The reset and approval endpoints are local demo controls and have no authentication. The existing CSV import interface accepts local filenames; keep this application on a trusted local machine.

SQLite persists searches, imports, facts, outreach, conversations, negotiation sessions, offers, actions, guardrail decisions, broker state, queued replies and non-binding opportunities. Use `DATABASE_PATH` to isolate demos. Reset restores a known seed state. The realtime event stream is process-local; the frontend retrieves stored snapshots after reconnection.

For offline use, leave the optional LLM API key empty. Negotiation demo parsing, rules and comparisons run deterministically on the local machine. Dependency and browser installation are setup steps, not runtime requirements.

A future shared deployment would need authentication, per-user data access, import path restrictions, retention controls, and a shared scheduling/event infrastructure. Those are outside this local messaging refactor. See the root README for the implemented workflow and test commands.

The revised Issues #27/#28 acceptance scenario is documented in
[the simulator judging guide](simulator-validation.md). It uses synthetic data,
blank LLM credentials, normal adapter/worker reply handling, source-linked facts,
idempotent outreach and draft preparation, realtime ranking refresh, explicit
approval pauses and a deterministic final comparison. Tests must use their own
databases and block external browser traffic. This is simulator validation, not
evidence of external provider delivery or production readiness.
