import {
  ChatResponse,
  ConversationMessage,
  DemoRepliesApplyResponse,
  DemoResetResponse,
  FollowUpResponse,
  ImportSummary,
  ListingCard,
  LivingConditionFact,
  OutreachStartResponse,
  UserSearchPolicy
} from "./types";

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

export async function resetDemo(): Promise<DemoResetResponse> {
  const response = await fetch(`${API_BASE}/api/imports/demo-reset`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ apply_demo_replies: false })
  });

  if (!response.ok) {
    throw new Error(await responseError(response, "Demo could not be reset"));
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

/**
 * Returns a session's stored requirements, or null when it never searched.
 * Used on load to tell a restored session apart from a brand-new one.
 */
export async function fetchSessionPolicy(sessionId: string): Promise<UserSearchPolicy | null> {
  const response = await fetch(`${API_BASE}/api/chat/sessions/${encodeURIComponent(sessionId)}`);
  if (response.status === 404) return null;
  if (!response.ok) {
    throw new Error(await responseError(response, "Saved search could not be restored"));
  }
  const body: { policy: UserSearchPolicy } = await response.json();
  return body.policy;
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

export async function startOutreach(sessionId: string, listingIds: string[]): Promise<OutreachStartResponse> {
  const response = await fetch(`${API_BASE}/api/outreach/start`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId, listing_ids: listingIds, channel: "WHATSAPP" })
  });
  if (!response.ok) {
    throw new Error(await responseError(response, "Outreach request failed"));
  }
  return response.json();
}

export async function applyDemoReplies(): Promise<DemoRepliesApplyResponse> {
  const response = await fetch(`${API_BASE}/api/outreach/demo-replies/apply`, {
    method: "POST"
  });
  if (!response.ok) {
    throw new Error(await responseError(response, "Demo replies could not be applied"));
  }
  return response.json();
}

export async function fetchListingFacts(listingId: string): Promise<LivingConditionFact[]> {
  const response = await fetch(`${API_BASE}/api/listings/${listingId}/facts`);
  if (!response.ok) {
    throw new Error(await responseError(response, "Living condition facts could not be loaded"));
  }
  return response.json();
}

export async function fetchListingCard(listingId: string): Promise<ListingCard> {
  const response = await fetch(`${API_BASE}/api/listings/${listingId}`);
  if (!response.ok) {
    throw new Error(await responseError(response, "Listing could not be refreshed"));
  }
  return response.json();
}

export async function fetchListingConversation(listingId: string): Promise<ConversationMessage[]> {
  const response = await fetch(`${API_BASE}/api/listings/${listingId}/conversation`);
  if (!response.ok) {
    throw new Error(await responseError(response, "Conversation could not be loaded"));
  }
  return response.json();
}

export async function createFollowUp(listingId: string): Promise<FollowUpResponse> {
  const response = await fetch(`${API_BASE}/api/listings/${listingId}/follow-ups`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({})
  });
  if (!response.ok) {
    throw new Error(await responseError(response, "Follow-up could not be created"));
  }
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
