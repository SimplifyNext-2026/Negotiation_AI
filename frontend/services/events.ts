export function openEventStream(onMessage: (event: MessageEvent) => void) {
  const base = process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8000";
  const source = new EventSource(`${base}/api/events/stream`);
  source.onmessage = onMessage;
  return source;
}
