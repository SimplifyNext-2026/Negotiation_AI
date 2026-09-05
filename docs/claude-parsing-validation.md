# Claude Requirement Parsing — Live Validation

Manual acceptance record for issue #25: proving that Claude-backed requirement parsing
works in the real `POST /api/chat` flow, not just against test fakes.

- **Validated:** 2026-09-02
- **Model:** `claude-sonnet-5` (the model used for this historical validation; the current default is Haiku)
- **SDK:** `anthropic==1.2.0`, via `client.messages.parse(output_format=UserSearchPolicy)`
- **Result:** 48/48 live checks passed; 174 backend tests pass; frontend production build passes

## Credit safety

Automated tests never call Anthropic. `backend/tests/conftest.py` blanks
`ANTHROPIC_API_KEY` at import time, so `get_chat_requirement_agent` returns `None` and the
suite exercises the deterministic parser. Every provider test injects a fake client.
Live calls happen only through the opt-in script below, which refuses to run without
`--live`.

## Setup

1. Copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY`.
2. Start the backend: `npm run dev:backend`

`get_settings` and `get_chat_requirement_agent` are `@lru_cache`d, so **any `.env` change
requires a backend restart** — editing the key in a running process has no effect.

## Running the validation

```bash
npm run validate:claude -- --live
npm run validate:claude -- --live --transcript /tmp/claude-validation.json
```

The script resets demo state, drives 14 conversation turns across 11 sessions, and prints
a PASS/FAIL line per assertion. Multi-turn scenarios share a session id, which is what
exercises the session-state merge.

To validate the fallback instead, restart the backend with the key unset and add
`--expect-fallback`:

```bash
ANTHROPIC_API_KEY="" npm run dev:backend
npm run validate:claude -- --live --expect-fallback
```

## How to tell which parser answered

Every chat response now names its parser in `activity`, so a passing demo can no longer be
silently running on the fallback:

| `activity` entry | Meaning |
| --- | --- |
| `Requirement parsed by Claude` | Claude parsed this turn |
| `Requirement parsed by fallback (Claude unavailable)` | Claude failed; deterministic parser answered |
| `Requirement parsed` | No `ANTHROPIC_API_KEY` configured |

## Recorded results — 2026-09-02

All 48 checks passed. Claude answered every non-greeting turn; the backend log recorded
zero `Natural-language parser failed` warnings, so the fallback never engaged.

| # | Scenario | Result |
| --- | --- | --- |
| E1 | English full requirement, area + `under S$1,500` + cooking | PASS — structured policy, listings returned |
| E2 | English `above S$1,000 and under S$1,400` | PASS — min 1000 / max 1400, direction correct |
| E3a | English requirement with no budget | PASS — `needs_max_budget`, clarification asked, no listings |
| E3b | Follow-up `1500` | PASS — merged; area and cooking survived |
| E3c | Follow-up adding `furnished` | PASS — new field set, all prior fields intact |
| E4 | English unlisted area (Tampines) | PASS — proves Claude ran; the regex has no Tampines alias |
| E5 | Bare `Hi` | PASS — greeting branch, no policy stored |
| E6 | `Hi there, how are you doing today?` | PASS — empty policy, no invented constraints |
| E7 | English contradictory range | PASS — `warnings` populated, clarification asked |
| K1 | Korean full requirement | PASS — same policy as E1 |
| K2 | Korean `1000달러 이상 1400달러 이하` | PASS — min 1000 / max 1400 |
| K3a/b | Korean missing budget, then `1500` | PASS — merged, prior constraints survived |
| K4 | Korean small talk | PASS — no invented constraints |

### Fallback run

47/48 passed with the key unset. The single failure is **E4 (`area includes Tampines`)**,
which is the expected and correct outcome — that check exists specifically to detect
whether Claude ran, and the deterministic parser has no Tampines alias. Every other
scenario, including all Korean ones, still parsed correctly without Claude.

### Frontend pass

One English and one Korean conversation were driven through the real UI at
`http://127.0.0.1:3000`. Both produced the same policy (Clementi + West Coast + Clementi
New Town, max S$1,500, Common Room, cooking required), 24 matches, and 5 ranked outreach
candidates. `Requirement parsed by Claude` was visible in the Agent activity panel.

Known cosmetic gap, out of scope for this issue: clarification replies are hardcoded
English, so a Korean conversation gets an English budget question. Worth folding into #30.

## Defects found and fixed

The live run exposed one real defect with three manifestations. `_parse_chat_requirement`
merged the deterministic parser **over** Claude for every field, but the regex parser
matches keywords positionally and cannot read negation:

| Input | Before | After |
| --- | --- | --- |
| `near Bishan, definitely not Clementi` | searched **Clementi** | searches Bishan |
| `I don't need cooking facilities` | `cooking_allowed=True` (hard constraint) | `False` |
| `I would rather not have visitors over` | `visitors_allowed=True` | `False` |

`backend/app/orchestrator.py:_apply_deterministic_signals` now keeps only the two
deterministic signals that genuinely add value — exact rent-direction semantics, and area
alias expansion (Clementi also matching West Coast and Clementi New Town), the latter only
when both parsers agree on the same place. Claude owns every other field.

Regression coverage lives in `backend/tests/test_chat_api.py` and uses a stub provider, so
it costs nothing to run.

## Risks checked and not observed

- **Output truncation.** Sonnet 5 runs adaptive thinking by default, so thinking and JSON
  share the `ANTHROPIC_MAX_TOKENS=4096` budget. No turn was truncated and no parse failure
  occurred across 30+ live calls. Worth re-checking if the schema or prompt grows.
- **Silent fallback.** Zero fallback warnings during the run, now also visible in `activity`.

## Re-running before a demo

```bash
npm test                          # 174 backend tests, no credits spent
npm run test:frontend             # encoding + typecheck
npm --prefix frontend run build   # production build
npm run validate:claude -- --live # live matrix, spends a few cents
```
