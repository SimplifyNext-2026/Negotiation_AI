# Local negotiation architecture

The application consists of a FastAPI backend, SQLite persistence and a Next.js frontend. Messaging is entirely simulated.

## Boundaries

- Existing requirement parsing, property search, filtering/ranking, approved-listing imports and living-condition fact extraction retain their roles.
- `negotiation/requirements.py` extracts explicit negotiation permissions and opening terms alongside the existing search policy.
- `negotiation/engine.py` owns session transitions and orchestration. It depends on `MessagingAdapter`, not broker fixtures.
- `negotiation/agent.py` proposes bounded rent concessions from interpreted offers.
- `negotiation/guardrails.py` validates budget and rent, lease and move-in authority before sending, and before recording an opportunity.
- `negotiation/renderer.py` renders non-binding enquiries from validated actions.
- `negotiation/offer_interpreter.py` extracts offers and conditions from incoming text.
- `negotiation/comparator.py` ranks non-binding opportunities by rent and MRT distance.
- `adapters/messaging/simulator.py` is the only messaging implementation, named `SimulatedWhatsAppAdapter`.
- `simulator/broker.py` dispatches structured rules to separate personality handlers. Scenarios live in `backend/data/brokers.json`.

```mermaid
flowchart TD
    Search[Requirements and property shortlist] --> Session[Persisted negotiation session]
    Session --> Agent[Negotiation Agent]
    Agent --> Policy[Guardrails]
    Policy -->|approved| Render[Message Renderer]
    Policy -->|outside authority| Approval[User escalation]
    Approval -->|explicit choice| Policy
    Render --> Boundary[MessagingAdapter]
    Boundary --> Sim[SimulatedWhatsAppAdapter]
    Sim --> Broker[BrokerSimulator]
    Broker --> Queue[Persisted reply queue with due time]
    Queue --> Sim
    Sim --> Interpret[Offer Interpreter]
    Interpret --> Agent
    Interpret --> Terminal[Deal found or rejected]
    Agent --> Limit[Maximum rounds reached]
    Terminal --> Compare[Deal Comparator]
```

## Persistence and scheduling

Each message includes a unique local ID, conversation ID, listing ID, contact ID, direction, sender, body and timestamp. Listing-level history also remains available to the existing detail view. Conversation endpoints filter by conversation ID, preventing two sessions for one listing from sharing negotiation context.

SQLite JSON mappings persist sessions, offers, actions, guardrail decisions, deals, messages, broker states and pending replies. Reentrant transactions commit all changes in a negotiation step together. Concurrent duplicate starts reuse the same user-session/listing conversation; concurrent receive attempts consume a reply once.

The adapter schedules a reply at a configurable timestamp. `receive_message` immediately returns `None` while it is not due. An application-lifespan worker checks sessions every 100 ms. Tests use zero delays or inject a clock and never sleep for broker delays.

## State transitions

A session starts `ACTIVE`, passes guardrails and sends its first proposal, then becomes `WAITING_FOR_REPLY`. A broker response may yield a counter, `REJECTED`, `DEAL_FOUND`, or `USER_ESCALATION`. Each outbound proposal consumes one round; once the configured maximum is reached, no further proposal is sent. A messaging failure produces `FAILED`.

An escalation persists the proposed action and reason. Allowing a lease or move-in condition updates the approved term only for that session and revalidates the action. Rejecting terminates the conversation. Keeping the original lease produces a counter and remains subject to the same round limit.

`DEAL_FOUND` means a non-binding opportunity; binding acceptance is unsupported.

## Frontend

The broker demo panel shows broker/listing identity, simulated conversation label, message bubbles, timestamps, typing state, round/status, approval controls, ranked deals and backend activity. SSE plus periodic persisted snapshots support live progress and reload recovery. The original search workspace and information-only outreach remain accessible.

Reset clears domain state and returns to the original seed. Scenario definitions are immutable configuration; mutable broker state and queued replies live in SQLite. Run one local backend process.
