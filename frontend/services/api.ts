import { ChatResponse, ImportSummary, ListingCard } from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8000";

export async function importSeedListings(): Promise<ImportSummary> {
  const response = await fetch(`${API_BASE}/api/imports/seed`, {
    method: "POST"
  });

  if (!response.ok) {
    throw new Error(await responseError(response, "Approved listing import failed"));
  }

  return response.json();
}

export async function postChat(sessionId: string, message: string): Promise<ChatResponse> {
  const response = await fetch(`${API_BASE}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId, message })
  });
  if (!response.ok) {
    throw new Error(await responseError(response, "Chat request failed"));
  }
  return response.json();
}

export async function fetchListingCards(sessionId?: string): Promise<ListingCard[]> {
  const url = new URL(`${API_BASE}/api/listings`);
  if (sessionId) url.searchParams.set("session_id", sessionId);

  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(await responseError(response, "Approved listings could not be loaded"));
  }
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

async function responseError(response: Response, fallback: string): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body.detail === "string") return body.detail;
    if (typeof body.detail?.message === "string") return body.detail.message;
  } catch {
    // Keep the stable fallback when the backend returns a non-JSON error.
  }
  return fallback;
}
