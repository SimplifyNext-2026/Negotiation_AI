const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8000";

export async function postChat(sessionId: string, message: string) {
  const response = await fetch(`${API_BASE}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId, message })
  });
  if (!response.ok) throw new Error("Chat request failed");
  return response.json();
}

export async function startOutreach(sessionId: string, listingIds: string[]) {
  const response = await fetch(`${API_BASE}/api/outreach/start`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId, listing_ids: listingIds, channel: "WHATSAPP" })
  });
  if (!response.ok) throw new Error("Outreach request failed");
  return response.json();
}
