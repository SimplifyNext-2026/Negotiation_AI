export const DOMAIN_EVENT_TYPES = [
  "LISTINGS_IMPORTED", "LISTING_MATCHED", "OUTREACH_STARTED", "MESSAGE_SENT",
  "MESSAGE_SEND_FAILED", "MESSAGE_DELIVERY_UPDATED", "MESSAGE_RECEIVED",
  "FACT_EXTRACTED", "FOLLOW_UP_REQUIRED",
  "NEW_PHOTO_RECEIVED", "AVAILABILITY_CONFIRMED", "USER_REVIEW_REQUIRED"
] as const;

export type DomainEventType = typeof DOMAIN_EVENT_TYPES[number];
export type RealtimeConnectionState = "connecting" | "connected" | "disconnected";
export type DomainEventPayload = {
  listing_id?: string;
  session_id?: string | null;
  message_id?: string | null;
  fact_id?: string;
  field?: string;
  status?: string;
  [key: string]: unknown;
};

export function openEventStream(callbacks: {
  onEvent: (event: { type: DomainEventType; payload: DomainEventPayload }) => void;
  onConnectionChange: (state: RealtimeConnectionState) => void;
  onError?: (error: Event) => void;
}) {
  const base = process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8000";
  const source = new EventSource(`${base}/api/events/stream`);
  const listeners = new Map<DomainEventType, EventListener>();

  callbacks.onConnectionChange("connecting");
  source.onopen = () => callbacks.onConnectionChange("connected");
  source.onerror = (error) => {
    callbacks.onConnectionChange(source.readyState === EventSource.CLOSED ? "disconnected" : "connecting");
    callbacks.onError?.(error);
  };
  for (const type of DOMAIN_EVENT_TYPES) {
    const listener: EventListener = (rawEvent) => {
      try {
        callbacks.onEvent({ type, payload: JSON.parse((rawEvent as MessageEvent<string>).data) as DomainEventPayload });
      } catch {
        // Keep listening after a malformed event.
      }
    };
    listeners.set(type, listener);
    source.addEventListener(type, listener);
  }
  return {
    close() {
      for (const [type, listener] of listeners) source.removeEventListener(type, listener);
      source.close();
      callbacks.onConnectionChange("disconnected");
    }
  };
}
