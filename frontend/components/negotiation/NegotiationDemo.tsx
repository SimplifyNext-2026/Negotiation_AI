"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { ListingCard, ConversationMessage } from "../../services/types";
import { apiFetch } from "../../services/transport";
import { openEventStream } from "../../services/events";
import { DealComparison, type Comparison } from "./DealComparison";

type Action = { rent: number; lease_months: number; move_in: string | null };
type Session = {
  conversation_id: string; listing_id: string; listing_name: string; broker_name: string;
  status: string; rounds: number; max_rounds: number; reason: string | null;
  pending_action: Action | null; terms: { lease_months: number; move_in: string | null };
};
type Snapshot = {
  conversations: Session[];
  comparison?: Comparison;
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
  const shortlist = listings.slice(0, 5);
  const shortlistKey = shortlist.map(listing => listing.listing_id).join(",");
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

  const currentIds = new Set(shortlist.map(listing => listing.listing_id));
  const comparedIds = snapshot.comparison?.rows.length ? new Set(snapshot.comparison.rows.map(row => row.listing_id)) : currentIds;
  const conversations = snapshot.conversations.filter(conversation => comparedIds.has(conversation.listing_id))
    .sort((a, b) => shortlist.findIndex(listing => listing.listing_id === a.listing_id) - shortlist.findIndex(listing => listing.listing_id === b.listing_id));
  const allStarted = shortlist.length > 0 && shortlist.every(listing => conversations.some(conversation => conversation.listing_id === listing.listing_id));
  const workflowCounts = conversations.reduce((counts, conversation) => {
    const tone = conversationStateView(conversation.status).tone;
    counts[tone] = (counts[tone] ?? 0) + 1;
    return counts;
  }, {} as Record<string, number>);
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
  async function retryRefresh() {
    setBusy(true); setError(null); setConnectionError(null);
    try {
      const { result, entries } = await refresh();
      setSnapshot(result); setThreads(Object.fromEntries(entries));
    } catch (e) {
      setConnectionError(e instanceof Error ? e.message : "Could not refresh negotiations");
    } finally {
      setBusy(false);
    }
  }

  return <section className="negotiationDemo" aria-label="Simulated broker negotiations">
    <div className="negotiationHeading">
      <div><h2>Broker conversations — Demo Mode</h2><p>Synthetic listings and broker conversations. All messages stay local.</p></div>
      <button type="button" onClick={() => void start()} disabled={!available || busy || allStarted || shortlist.length === 0}>
        {busy ? "Working..." : "Run negotiation demo"}
      </button>
    </div>
    <div className="negotiationWorkflow" aria-label="Negotiation workflow status">
      <span><strong>{workflowCounts.processing ?? 0}</strong> processing</span>
      <span><strong>{workflowCounts.waiting ?? 0}</strong> waiting</span>
      <span className={workflowCounts.review ? "needsReview" : undefined}><strong>{workflowCounts.review ?? 0}</strong> need review</span>
      <span><strong>{workflowCounts.complete ?? 0}</strong> completed</span>
    </div>
    {shortlist.length === 0 ? <p className="demoPrompt">Find listings in chat first, then negotiate your top five choices here.</p> : <div className="demoPrompt"><p>Your top {shortlist.length} chat choices. Opening offers start around 10% below asking, within your budget. Lease and move-in changes need your approval.</p><ol>{shortlist.map(listing => <li key={listing.listing_id}>{listing.title} · S${listing.monthly_rent.toLocaleString()}/month</li>)}</ol></div>}
    {error || connectionError ? <div className="operationError" role="alert"><p>{error ?? connectionError}</p><button type="button" onClick={() => void retryRefresh()} disabled={busy}>Retry negotiation status</button></div> : null}
    {notice ? <p role="status">{notice}</p> : null}
    {conversations.length > 0 && snapshot.comparison
      ? <DealComparison comparison={snapshot.comparison} /> : null}
    <div className="brokerGrid">
      {conversations.map((conversation) => {
        const stateView = conversationStateView(conversation.status);
        return <article className="brokerConversation" key={conversation.conversation_id} aria-label={`Conversation with ${conversation.broker_name}`}>
        <header><h3>{conversation.broker_name} · Listing Agent</h3><p>{conversation.listing_name}</p><small>Synthetic broker conversation</small></header>
        <div className={`negotiationStatus ${stateView.tone} ${conversation.status}`} role="status">
          <strong>{stateView.label}</strong>
          <span>{stateView.detail} Round {conversation.rounds}/{conversation.max_rounds}.</span>
        </div>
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
      </article>;})}
    </div>
    {conversations.length > 0 ? <div className="negotiationSummary">
      <section aria-label="Negotiation agent activity"><h3>Live agent activity</h3><ol className="negotiationActivity">{snapshot.activity.filter(action => conversations.some(conversation => conversation.conversation_id === action.conversation_id)).slice(-12).map((a, i) => <li key={`${a.timestamp}-${i}`}>{snapshot.conversations.find(c => c.conversation_id === a.conversation_id)?.broker_name}: {a.text}</li>)}</ol></section>
    </div> : null}
  </section>;
}

function conversationStateView(status: string): { tone: "processing" | "waiting" | "review" | "complete"; label: string; detail: string } {
  if (status === "ACTIVE") return { tone: "processing", label: "Processing reply", detail: "The agent is deciding the next safe action." };
  if (status === "WAITING_FOR_REPLY") return { tone: "waiting", label: "Waiting for reply", detail: "Outreach was sent and the broker response is pending." };
  if (status === "USER_ESCALATION") return { tone: "review", label: "Review required", detail: "The agent is paused until you approve or reject the condition." };
  if (status === "DEAL_FOUND") return { tone: "complete", label: "Completed: opportunity found", detail: "This non-binding outcome is ready to compare." };
  if (status === "REJECTED") return { tone: "complete", label: "Completed: no agreement", detail: "The broker rejected the negotiation." };
  if (status === "MAX_NEGOTIATION_ROUNDS") return { tone: "complete", label: "Completed: round limit", detail: "The conversation reached its configured limit." };
  return { tone: "complete", label: `Completed: ${status.replaceAll("_", " ").toLowerCase()}`, detail: "This conversation is no longer running." };
}
