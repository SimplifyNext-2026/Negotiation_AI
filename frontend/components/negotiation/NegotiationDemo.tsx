"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { ListingCard, ConversationMessage } from "../../services/types";
import { apiFetch } from "../../services/transport";
import { openEventStream } from "../../services/events";

type Action = { rent: number; lease_months: number; move_in: string | null };
type Session = {
  conversation_id: string; listing_id: string; listing_name: string; broker_name: string;
  status: string; rounds: number; max_rounds: number; reason: string | null;
  pending_action: Action | null; terms: { lease_months: number; move_in: string | null };
};
type Snapshot = {
  conversations: Session[];
  deals: Array<Action & { rank: number; listing_name: string; listing_id: string }>;
  activity: Array<{ conversation_id: string; text: string; timestamp: string }>;
};
async function api<T>(path: string, body?: unknown): Promise<T> {
  const response = await apiFetch(`/api/negotiations${path}`, body === undefined ? undefined : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new Error(typeof error?.detail === "string" ? error.detail : "Negotiation request failed");
  }
  return response.json() as Promise<T>;
}

export function NegotiationDemo({ sessionId, listings, available = true }: {
  sessionId: string; listings: ListingCard[]; available?: boolean;
}) {
  const [snapshot, setSnapshot] = useState<Snapshot>({ conversations: [], deals: [], activity: [] });
  const [threads, setThreads] = useState<Record<string, ConversationMessage[]>>({});
  const panels = useRef<Record<string, HTMLDivElement | null>>({});
  const lastMessages = useRef<Record<string, string | null>>({});
  useEffect(() => {
    for (const [id, messages] of Object.entries(threads)) {
      const last = messages.at(-1)?.message_id ?? null;
      const panel = panels.current[id];
      if (panel && last !== lastMessages.current[id]) panel.scrollTop = panel.scrollHeight;
      lastMessages.current[id] = last;
    }
  }, [threads]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const refresh = useCallback(async () => {
    const result = await api<Snapshot>(`/sessions/${encodeURIComponent(sessionId)}`);
    const entries = await Promise.all(result.conversations.map(async (s) => [s.conversation_id,
      await api<ConversationMessage[]>(`/conversations/${s.conversation_id}/messages`)] as const));
    return { result, entries };
  }, [sessionId]);

  useEffect(() => {
    let current = true;
    let loading = false;
    const update = async () => {
      if (loading) return;
      loading = true;
      try {
        const { result, entries } = await refresh();
        if (current) { setSnapshot(result); setThreads(Object.fromEntries(entries)); setConnectionError(null); }
      } catch (e) { if (current) setConnectionError(e instanceof Error ? e.message : "Could not refresh negotiations"); }
      finally { loading = false; }
    };
    void update();
    const timer = setInterval(() => void update(), 750);
    const stream = openEventStream({ onConnectionChange: () => undefined, onEvent: ({ type }) => {
      if (type === "NEGOTIATION_UPDATED") void update();
    } });
    return () => { current = false; clearInterval(timer); stream.close(); };
  }, [refresh]);

  const shortlist = listings.slice(0, 5);
  const currentIds = new Set(shortlist.map(listing => listing.listing_id));
  const conversations = snapshot.conversations.filter(conversation => currentIds.has(conversation.listing_id))
    .sort((a, b) => shortlist.findIndex(listing => listing.listing_id === a.listing_id) - shortlist.findIndex(listing => listing.listing_id === b.listing_id));
  const allStarted = shortlist.length > 0 && shortlist.every(listing => conversations.some(conversation => conversation.listing_id === listing.listing_id));
  const shortlistKey = shortlist.map(listing => listing.listing_id).join(",");
  useEffect(() => { setNotice(null); setError(null); }, [shortlistKey]);

  async function start() {
    setBusy(true); setError(null);
    try {
      await api<Session[]>("/shortlist", { session_id: sessionId, listing_ids: shortlist.map(listing => listing.listing_id) });
      const { result, entries } = await refresh();
      setSnapshot(result); setThreads(Object.fromEntries(entries));
      setNotice(`Negotiating your top ${shortlist.length} chat ${shortlist.length === 1 ? "choice" : "choices"}.`);
    }
    catch (e) { setError(e instanceof Error ? e.message : "Could not start demo"); }
    finally { setBusy(false); }
  }
  async function approve(conversation: Session, decision: string) {
    setBusy(true); setError(null);
    try { await api(`/conversations/${conversation.conversation_id}/approval`, { decision }); }
    catch (e) { setError(e instanceof Error ? e.message : "Could not apply decision"); }
    finally { setBusy(false); }
  }

  return <section className="negotiationDemo" aria-label="Simulated broker negotiations">
    <div className="negotiationHeading">
      <div><h2>Broker conversations — Demo Mode</h2><p>Local, simulated WhatsApp-style conversations. No external messages are sent.</p></div>
      <button type="button" onClick={() => void start()} disabled={!available || busy || allStarted || shortlist.length === 0}>
        {busy ? "Working..." : "Run negotiation demo"}
      </button>
    </div>
    {shortlist.length === 0 ? <p className="demoPrompt">Find listings in chat first, then negotiate your top five choices here.</p> : <div className="demoPrompt"><p>Your top {shortlist.length} chat choices. Opening offers start around 10% below asking, within your budget. Lease and move-in changes need your approval.</p><ol>{shortlist.map(listing => <li key={listing.listing_id}>{listing.title} · S${listing.monthly_rent.toLocaleString()}/month</li>)}</ol></div>}
    {error || connectionError ? <p role="alert">{error ?? connectionError}</p> : null}
    {notice ? <p role="status">{notice}</p> : null}
    <div className="brokerGrid">
      {conversations.map((conversation) => <article className="brokerConversation" key={conversation.conversation_id} aria-label={`Conversation with ${conversation.broker_name}`}>
        <header><h3>{conversation.broker_name} · Listing Agent</h3><p>{conversation.listing_name}</p><small>Simulated WhatsApp Conversation</small></header>
        <p className={`negotiationStatus ${conversation.status}`} role="status">{conversation.status.replaceAll("_", " ")} · Round {conversation.rounds}/{conversation.max_rounds}</p>
        <div className="brokerMessages" ref={node => { panels.current[conversation.conversation_id] = node; }} aria-label={`Messages with ${conversation.broker_name}`}>
          {(threads[conversation.conversation_id] ?? []).map((message) => <div className={`bubble ${message.direction}`} key={message.message_id}>
            <strong>{message.direction === "outbound" ? "Agent" : conversation.broker_name}</strong>
            <p>{message.body}</p>
            {message.created_at ? <time dateTime={message.created_at}>{new Date(message.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</time> : null}
          </div>)}
        </div>
        {conversation.status === "WAITING_FOR_REPLY" ? <p className="brokerWaiting" role="status">● Broker is typing...</p> : null}
        {conversation.status === "ACTIVE" && conversation.rounds > 0 ? <p className="brokerWaiting" role="status">● Agent is deciding the counteroffer...</p> : null}
        {conversation.status === "USER_ESCALATION" ? <div className="approvalCard">
          <h4>⚠ Approval Required</h4><p>{conversation.reason}</p>
          <div className="approvalActions">
            {conversation.pending_action?.lease_months !== conversation.terms.lease_months ? <>
              <button disabled={busy} onClick={() => void approve(conversation, "allow_lease")}>Allow {conversation.pending_action?.lease_months} months</button>
              <button disabled={busy} onClick={() => void approve(conversation, "keep_lease")}>Counter with {conversation.terms.lease_months} months</button>
            </> : null}
            {conversation.pending_action?.move_in !== conversation.terms.move_in ? <button disabled={busy} onClick={() => void approve(conversation, "allow_move_in")}>Allow move-in {conversation.pending_action?.move_in}</button> : null}
            <button disabled={busy} onClick={() => void approve(conversation, "reject")}>Reject condition</button>
          </div>
        </div> : null}
        {conversation.status !== "USER_ESCALATION" && conversation.reason ? <p>{conversation.reason}</p> : null}
      </article>)}
    </div>
    {conversations.length > 0 ? <div className="negotiationSummary">
      <section aria-label="Ranked deals"><h3>Ranked deals</h3><p>Non-binding opportunities, ranked by rent then MRT distance.</p>
        {snapshot.deals.filter(deal => currentIds.has(deal.listing_id)).length === 0 ? <p>No confirmed opportunities yet.</p> : <ol>{snapshot.deals.filter(deal => currentIds.has(deal.listing_id)).map((d) => <li key={d.rank}>{d.listing_name} — <strong>${d.rent.toLocaleString()}/month</strong> · {d.lease_months} months{d.move_in ? ` · Move-in ${d.move_in}` : ""}</li>)}</ol>}
      </section>
      <section aria-label="Negotiation agent activity"><h3>Live agent activity</h3><ol className="negotiationActivity">{snapshot.activity.filter(action => conversations.some(conversation => conversation.conversation_id === action.conversation_id)).slice(-12).map((a, i) => <li key={`${a.timestamp}-${i}`}>{snapshot.conversations.find(c => c.conversation_id === a.conversation_id)?.broker_name}: {a.text}</li>)}</ol></section>
    </div> : null}
  </section>;
}
