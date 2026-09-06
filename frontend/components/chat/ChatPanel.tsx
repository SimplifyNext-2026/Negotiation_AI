"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { Send } from "lucide-react";

import { createFollowUp, postChat } from "../../services/api";
import { ChatMessage, ChatResponse, ImportState } from "../../services/types";
import { AgentActivity } from "./AgentActivity";

const INITIAL_MESSAGES: ChatMessage[] = [
  {
    id: "assistant-welcome",
    role: "assistant",
    body: "Tell me your preferred area, monthly budget, and living requirements."
  }
];

export function ChatPanel({
  importState,
  onSearchResults,
  sessionId,
  followUpListingIds = [],
  onFollowUpCreated
}: {
  importState: ImportState;
  onSearchResults?: (response: ChatResponse) => void;
  sessionId: string;
  followUpListingIds?: string[];
  onFollowUpCreated?: () => Promise<void>;
}) {
  const [messages, setMessages] = useState<ChatMessage[]>(INITIAL_MESSAGES);
  const [input, setInput] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [followUpError, setFollowUpError] = useState<string | null>(null);
  const [isCreatingFollowUp, setIsCreatingFollowUp] = useState(false);
  const [chatActivities, setChatActivities] = useState<string[]>([]);
  const messageCounter = useRef(0);
  const transcriptEnd = useRef<HTMLDivElement | null>(null);
  const chatUnavailable = importState.status !== "ready";

  useEffect(() => {
    transcriptEnd.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isSubmitting]);

  function nextMessage(role: ChatMessage["role"], body: string): ChatMessage {
    messageCounter.current += 1;
    return {
      id: `${role}-${messageCounter.current}`,
      role,
      body
    };
  }

  async function submitMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const submittedMessage = input.trim();
    if (!submittedMessage || isSubmitting || chatUnavailable) return;

    setMessages((current) => [
      ...current,
      nextMessage("user", submittedMessage)
    ]);
    setInput("");
    setError(null);
    setIsSubmitting(true);

    try {
      const response = await postChat(sessionId, submittedMessage);
      setMessages((current) => [
        ...current,
        nextMessage("assistant", response.reply)
      ]);
      setChatActivities(response.activity);
      onSearchResults?.(response);
    } catch (requestError: unknown) {
      const errorMessage = requestError instanceof Error
        ? requestError.message
        : "Chat request failed";
      setError(errorMessage);
    } finally {
      setIsSubmitting(false);
    }
  }

  async function prepareFollowUp() {
    const listingId = followUpListingIds[0];
    if (!listingId || isCreatingFollowUp) return;

    setIsCreatingFollowUp(true);
    setFollowUpError(null);
    try {
      const response = await createFollowUp(listingId);
      setMessages((current) => [
        ...current,
        nextMessage("assistant", `Follow-up prepared for ${listingId}:\n${response.message.body}`)
      ]);
      await onFollowUpCreated?.();
    } catch (requestError: unknown) {
      const errorMessage = requestError instanceof Error
        ? requestError.message
        : "Follow-up could not be created";
      setFollowUpError(errorMessage);
    } finally {
      setIsCreatingFollowUp(false);
    }
  }

  return (
    <section className="chatPanel">
      <div className={`stageBanner ${isSubmitting ? "processing" : chatActivities.length > 0 ? "complete" : "ready"}`} aria-live="polite">
        <span className="stageDot" aria-hidden="true" />
        <div>
          <strong>{isSubmitting ? "Searching approved listings" : chatActivities.length > 0 ? "Search complete" : "Ready to search"}</strong>
          <span>{isSubmitting ? "The agent is interpreting your requirements and ranking matches." : chatActivities.length > 0 ? "Review the ranked matches, then start outreach or negotiation." : "Enter an area and maximum monthly budget to begin."}</span>
        </div>
      </div>
      <div className="chatScroll" aria-live="polite" aria-label="Chat transcript">
        {messages.map((message) => (
          <div
            className={`message ${message.role === "user" ? "user" : "agent"}`}
            key={message.id}
          >
            <pre>{message.body}</pre>
          </div>
        ))}
        {isSubmitting ? (
          <div className="message agent" aria-label="Assistant is responding">
            <pre>Searching and ranking approved listings...</pre>
          </div>
        ) : null}
        {error ? <p className="chatError" role="alert">{error}</p> : null}
        {followUpListingIds.length > 0 ? (
          <div className="message agent followUpPrompt">
            <pre>{`${followUpListingIds.length} listing${followUpListingIds.length === 1 ? "" : "s"} need clarification. Prepare a follow-up?`}</pre>
            <button type="button" onClick={() => void prepareFollowUp()} disabled={isCreatingFollowUp}>
              {isCreatingFollowUp ? "Preparing" : `Prepare follow-up for ${followUpListingIds[0]}`}
            </button>
            {followUpError ? <p className="chatError" role="alert">{followUpError}</p> : null}
          </div>
        ) : null}
        <div ref={transcriptEnd} />
      </div>
      <AgentActivity importState={importState} chatActivities={chatActivities} />
      <form className="composer" onSubmit={submitMessage} aria-busy={isSubmitting}>
        <input
          aria-label="Message"
          placeholder="Ask about area, budget, move-in date, or living rules"
          value={input}
          onChange={(event) => setInput(event.target.value)}
          disabled={isSubmitting || chatUnavailable}
        />
        <button
          className="primary"
          type="submit"
          aria-label={isSubmitting ? "Sending message" : "Send message"}
          disabled={isSubmitting || chatUnavailable || !input.trim()}
        >
          {isSubmitting ? "Sending..." : <Send size={16} aria-hidden="true" focusable="false" />}
        </button>
      </form>
    </section>
  );
}
