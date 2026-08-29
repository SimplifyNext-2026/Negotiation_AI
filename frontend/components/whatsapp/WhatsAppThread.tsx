"use client";

import { useEffect, useState } from "react";

import { fetchListingConversation } from "../../services/api";
import { formatBackendLabel, formatStatusLabel } from "../../services/displayText";
import { ConversationMessage, LivingConditionFact } from "../../services/types";

type ConversationLoadState =
  | { status: "loading" }
  | { status: "ready"; messages: ConversationMessage[] }
  | { status: "error"; message: string };

export function WhatsAppThread({ listingId, facts, view = "thread", refreshVersion = 0 }: {
  listingId: string;
  facts: LivingConditionFact[];
  view?: "thread" | "timeline";
  refreshVersion?: number;
}) {
  const [loadState, setLoadState] = useState<ConversationLoadState>({ status: "loading" });

  useEffect(() => {
    let isCurrent = true;
    setLoadState({ status: "loading" });
    fetchListingConversation(listingId)
      .then((messages) => {
        if (isCurrent) setLoadState({ status: "ready", messages });
      })
      .catch((error: unknown) => {
        if (!isCurrent) return;
        const message = error instanceof Error ? error.message : "Conversation could not be loaded";
        setLoadState({ status: "error", message });
      });
    return () => { isCurrent = false; };
  }, [listingId, refreshVersion]);

  if (loadState.status === "loading") return <p className="conversationState">Loading conversation...</p>;
  if (loadState.status === "error") return <p className="conversationState error" role="alert">{loadState.message}</p>;
  if (loadState.messages.length === 0) return <p className="conversationState">No contact activity yet.</p>;
  if (view === "timeline") return <ContactTimeline messages={loadState.messages} facts={facts} />;

  return (
    <div className="thread">
      {loadState.messages.map((message, index) => (
        <article className={`bubble ${message.direction}`} key={message.message_id ?? `${message.direction}-${message.created_at ?? index}`}>
          <div className="messageHeader">
            <strong>{message.sender}</strong>
            {message.created_at ? <time dateTime={message.created_at}>{formatTimestamp(message.created_at)}</time> : null}
          </div>
          <div className="messageBody">{message.body}</div>
          <MessageMetadata message={message} />
        </article>
      ))}
    </div>
  );
}

function ContactTimeline({ messages, facts }: { messages: ConversationMessage[]; facts: LivingConditionFact[] }) {
  const factsById = new Map(facts.map((fact) => [fact.fact_id, fact]));
  const chronologicalMessages = messages
    .map((message, index) => ({ message, index, timestamp: parseTimestamp(message.created_at) }))
    .sort((left, right) => {
      if (left.timestamp === null && right.timestamp === null) return left.index - right.index;
      if (left.timestamp === null) return 1;
      if (right.timestamp === null) return -1;
      return left.timestamp - right.timestamp || left.index - right.index;
    })
    .map(({ message }) => message);
  return (
    <ol className="contactTimeline">
      {chronologicalMessages.map((message, index) => {
        const sourceFacts = message.source_fact_ids
          .map((factId) => factsById.get(factId))
          .filter((fact): fact is LivingConditionFact => fact !== undefined);
        return (
          <li key={message.message_id ?? `${message.direction}-${message.created_at ?? index}`}>
            <div className="timelineMarker" aria-hidden="true" />
            <div className="timelineContent">
              <div className="messageHeader">
                <strong>{timelineLabel(message)}</strong>
                {message.created_at ? <time dateTime={message.created_at}>{formatTimestamp(message.created_at)}</time> : null}
              </div>
              <p>{message.body}</p>
              <MessageMetadata message={message} />
              {sourceFacts.length > 0 ? (
                <div className="extractedFacts">
                  <strong>Facts extracted</strong>
                  <ul>{sourceFacts.map((fact) => <li key={fact.fact_id}>{formatField(fact.field)}; source {fact.source_message_id}</li>)}</ul>
                </div>
              ) : null}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function parseTimestamp(value: string | null): number | null {
  if (!value) return null;
  const timestamp = new Date(value).getTime();
  return Number.isNaN(timestamp) ? null : timestamp;
}

function MessageMetadata({ message }: { message: ConversationMessage }) {
  return (
    <div className="messageMetadata">
      {message.message_id ? <span>Message ID: {message.message_id}</span> : null}
      {message.direction === "outbound" && message.delivery_status ? <span className="deliveryStatus">Delivery: {formatStatusLabel(message.delivery_status)}</span> : null}
      {message.channel ? <span>Channel: {formatBackendLabel(message.channel)}</span> : null}
      {message.source_fact_ids.length > 0 ? <span>{message.source_fact_ids.length} parsed fact{message.source_fact_ids.length === 1 ? "" : "s"}</span> : null}
    </div>
  );
}

function timelineLabel(message: ConversationMessage): string {
  if (message.message_type === "FOLLOW_UP") return "Follow-up prepared";
  if (message.direction === "inbound") return "Contact reply received";
  return message.delivery_status ? `Outreach sent: ${formatStatusLabel(message.delivery_status)}` : "Agent message prepared";
}

function formatTimestamp(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function formatField(field: string): string {
  return formatBackendLabel(field);
}
