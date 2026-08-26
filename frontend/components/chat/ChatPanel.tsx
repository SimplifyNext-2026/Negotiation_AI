"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { Send } from "lucide-react";

import { postChat } from "../../services/api";
import { ChatMessage, ChatResponse, ImportState } from "../../services/types";
import { AgentActivity } from "./AgentActivity";


const DEMO_SESSION_ID = "SESSION_001";
const INITIAL_MESSAGES: ChatMessage[] = [
  {
    id: "assistant-welcome",
    role: "assistant",
    body: "Tell me your preferred area, monthly budget, and living requirements."
  }
];


export function ChatPanel({
  importState,
  onSearchResults
}: {
  importState: ImportState;
  onSearchResults?: (response: ChatResponse) => void;
}) {
  const [messages, setMessages] = useState<ChatMessage[]>(INITIAL_MESSAGES);
  const [input, setInput] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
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
      const response = await postChat(DEMO_SESSION_ID, submittedMessage);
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

  return (
    <section className="chatPanel">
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
            <pre>Thinking…</pre>
          </div>
        ) : null}
        {error ? <p className="chatError" role="alert">{error}</p> : null}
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
          {isSubmitting ? "Sending…" : <Send size={16} />}
        </button>
      </form>
    </section>
  );
}
