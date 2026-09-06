"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { NegotiationDemo } from "../components/negotiation/NegotiationDemo";
import { ChatPanel } from "../components/chat/ChatPanel";
import { PropertyWorkspace } from "../components/properties/PropertyWorkspace";
import {
  fetchListingCard,
  fetchListingCards,
  fetchSessionPolicy,
  importSeedListings,
  resetDemo
} from "../services/api";
import type { ListingFilter } from "../services/displayText";
import { DomainEventType, openEventStream, RealtimeConnectionState } from "../services/events";
import {
  ChatResponse,
  DemoRepliesApplyResponse,
  ImportState,
  ListingLoadState
} from "../services/types";

export default function Page() {
  const [demoSessionId, setDemoSessionId] = useState<string | null>(null);
  const [activeFilter, setActiveFilter] = useState<ListingFilter>("All");
  const [importState, setImportState] = useState<ImportState>({ status: "loading" });
  const [listingState, setListingState] = useState<ListingLoadState>({ status: "loading" });
  const [selectedListingId, setSelectedListingId] = useState<string | null>(null);
  const [emptyMessage, setEmptyMessage] = useState("No approved listings are available.");
  const [listingSessionId, setListingSessionId] = useState<string | null>(null);
  const [followUpListingIds, setFollowUpListingIds] = useState<string[]>([]);
  const [realtimeState, setRealtimeState] = useState<RealtimeConnectionState>("connecting");
  const [realtimeGeneration, setRealtimeGeneration] = useState(0);
  const [realtimeRefreshError, setRealtimeRefreshError] = useState<string | null>(null);
  const [factVersions, setFactVersions] = useState<Record<string, number>>({});
  const [conversationVersions, setConversationVersions] = useState<Record<string, number>>({});
  const [demoGeneration, setDemoGeneration] = useState(0);
  const [isResettingDemo, setIsResettingDemo] = useState(false);
  const [resetNotice, setResetNotice] = useState<string | null>(null);
  const [resetError, setResetError] = useState<string | null>(null);
  const [restoredNotice, setRestoredNotice] = useState<string | null>(null);
  const requestId = useRef(0);
  const demoSessionIdRef = useRef<string | null>(null);
  const listingSessionIdRef = useRef<string | null>(null);
  const refreshTimers = useRef(new Map<string, ReturnType<typeof setTimeout>>());
  const pendingRefreshes = useRef(new Map<string, { facts: boolean; conversation: boolean }>());
  const hasConnectedRef = useRef(false);
  const visibleListingIdsRef = useRef<string[]>([]);

  useEffect(() => {
    const sessionId = loadSessionId();
    demoSessionIdRef.current = sessionId;
    setDemoSessionId(sessionId);
  }, []);

  const loadApprovedListings = useCallback(async () => {
    const currentRequest = ++requestId.current;
    setImportState({ status: "loading" });
    setListingState({ status: "loading" });
    setActiveFilter("All");
    listingSessionIdRef.current = null;

    try {
      const summary = await importSeedListings();
      if (currentRequest !== requestId.current) return;
      setImportState({ status: "ready", summary });

      // A reload after a backend restart keeps its session id, so the search
      // that session already ran is restored instead of silently dropped.
      const sessionId = demoSessionIdRef.current;
      const restoredPolicy = sessionId
        ? await fetchSessionPolicy(sessionId).catch(() => null)
        : null;
      if (currentRequest !== requestId.current) return;

      const restoredSessionId = restoredPolicy && !restoredPolicy.needs_max_budget
        ? sessionId
        : null;
      const listings = await fetchListingCards(restoredSessionId ?? undefined);
      if (currentRequest !== requestId.current) return;
      setListingState({ status: "ready", listings });
      setSelectedListingId(listings[0]?.listing_id ?? null);
      setListingSessionId(restoredSessionId);
      listingSessionIdRef.current = restoredSessionId;
      setFollowUpListingIds([]);
      setRestoredNotice(restoredSessionId
        ? "Restored your previous search. Send a new message to change it."
        : null);
      setEmptyMessage("No approved listings are available.");
    } catch (error: unknown) {
      if (currentRequest !== requestId.current) return;
      const message = error instanceof Error
        ? error.message
        : "Approved listings could not be loaded";
      setImportState((current) => current.status === "ready"
        ? current
        : { status: "error", message });
      setListingState({ status: "error", message });
    }
  }, []);

  useEffect(() => {
    if (demoSessionId === null) return;
    void loadApprovedListings();

    return () => {
      requestId.current += 1;
    };
  }, [demoSessionId, loadApprovedListings]);

  const allListings = listingState.status === "ready" ? listingState.listings : [];

  useEffect(() => {
    visibleListingIdsRef.current = allListings.map((listing) => listing.listing_id);
  }, [allListings]);

  const filteredListings = useMemo(() => {
    if (activeFilter === "All") return allListings;
    return allListings.filter((listing) => (
      listing.status_label === activeFilter
      || listing.filter_tags.includes(activeFilter)
    ));
  }, [activeFilter, allListings]);

  const handleSearchResults = useCallback((response: ChatResponse) => {
    requestId.current += 1;
    listingSessionIdRef.current = response.session_id;
    setListingState({ status: "ready", listings: response.listings });
    setActiveFilter("All");
    setSelectedListingId(response.listings[0]?.listing_id ?? null);
    setListingSessionId(response.session_id);
    setEmptyMessage(response.policy.needs_max_budget
      ? "Add your maximum monthly budget in chat to see matching listings."
      : "No approved listings match the current requirements.");
  }, []);

  const refreshCurrentListings = useCallback(async () => {
    const currentRequest = ++requestId.current;
    const listings = await fetchListingCards(listingSessionId ?? undefined);
    if (currentRequest !== requestId.current) return;
    setListingState({ status: "ready", listings });
    setSelectedListingId((current) => (
      current && listings.some((listing) => listing.listing_id === current)
        ? current
        : listings[0]?.listing_id ?? null
    ));
  }, [listingSessionId]);

  const refreshRealtimeListings = useCallback(async () => {
    const currentRequest = requestId.current;
    const sessionId = listingSessionIdRef.current;
    const results = await fetchListingCards(sessionId ?? undefined);
    const listings = sessionId ? results.slice(0, 5) : results;
    if (currentRequest !== requestId.current) return;
    setListingState({ status: "ready", listings });
    setSelectedListingId((current) => (
      current && listings.some((listing) => listing.listing_id === current)
        ? current
        : listings[0]?.listing_id ?? null
    ));
  }, []);

  const refreshListingCard = useCallback(async (listingId: string) => {
    // New facts can change the entire ranking. Keep the visible shortlist equal
    // to the backend shortlist that the negotiation start validates.
    if (listingSessionIdRef.current) return refreshRealtimeListings();
    const currentRequest = requestId.current;
    const listing = await fetchListingCard(listingId, listingSessionIdRef.current ?? undefined);
    if (currentRequest !== requestId.current) return;
    setListingState((current) => {
      if (current.status !== "ready") return current;
      const index = current.listings.findIndex((item) => item.listing_id === listingId);
      if (index === -1) return current;
      const listings = [...current.listings];
      listings[index] = { ...listing, rank: current.listings[index].rank };
      return { status: "ready", listings };
    });
  }, [refreshRealtimeListings]);

  const handleDemoRepliesApplied = useCallback((result: DemoRepliesApplyResponse) => {
    setFollowUpListingIds(result.follow_up_required);
    setFactVersions((current) => incrementVersions(current, result.updated_listings));
    setConversationVersions((current) => incrementVersions(current, result.updated_listings));
  }, []);

  const handleDemoReset = useCallback(async () => {
    if (isResettingDemo) return;

    const currentRequest = ++requestId.current;
    for (const timer of refreshTimers.current.values()) clearTimeout(timer);
    refreshTimers.current.clear();
    pendingRefreshes.current.clear();
    listingSessionIdRef.current = null;
    setIsResettingDemo(true);
    setResetNotice(null);
    setResetError(null);
    setImportState({ status: "loading" });
    setListingState({ status: "loading" });

    try {
      const result = await resetDemo();
      const listings = await fetchListingCards();
      if (currentRequest !== requestId.current) return;

      setImportState({ status: "ready", summary: result.import_summary });
      setListingState({ status: "ready", listings });
      setActiveFilter("All");
      setSelectedListingId(listings[0]?.listing_id ?? null);
      setListingSessionId(null);
      const nextSessionId = resetSessionId();
      demoSessionIdRef.current = nextSessionId;
      setDemoSessionId(nextSessionId);
      setRestoredNotice(null);
      setFollowUpListingIds([]);
      setFactVersions({});
      setConversationVersions({});
      setEmptyMessage("No approved listings are available.");
      setDemoGeneration((current) => current + 1);
      setResetNotice(`Demo reset complete. ${result.import_summary.listing_count} seed listings loaded.`);
    } catch (error: unknown) {
      if (currentRequest !== requestId.current) return;
      const message = error instanceof Error ? error.message : "Demo could not be reset";
      setImportState({ status: "error", message });
      setListingState({ status: "error", message });
      setResetError(message);
    } finally {
      if (currentRequest === requestId.current) setIsResettingDemo(false);
    }
  }, [isResettingDemo]);

  const scheduleListingRefresh = useCallback((listingId: string, eventType: DomainEventType) => {
    const pending = pendingRefreshes.current.get(listingId) ?? { facts: false, conversation: false };
    pending.facts ||= ["MESSAGE_RECEIVED", "FACT_EXTRACTED", "FOLLOW_UP_REQUIRED", "NEW_PHOTO_RECEIVED", "AVAILABILITY_CONFIRMED", "USER_REVIEW_REQUIRED"].includes(eventType);
    pending.conversation ||= [
      "MESSAGE_SENT",
      "MESSAGE_SEND_FAILED",
      "NEGOTIATION_UPDATED",
      "MESSAGE_RECEIVED",
      "FOLLOW_UP_REQUIRED"
    ].includes(eventType);
    pendingRefreshes.current.set(listingId, pending);

    const existingTimer = refreshTimers.current.get(listingId);
    if (existingTimer) clearTimeout(existingTimer);
    refreshTimers.current.set(listingId, setTimeout(() => {
      const refresh = pendingRefreshes.current.get(listingId);
      pendingRefreshes.current.delete(listingId);
      refreshTimers.current.delete(listingId);
      void refreshListingCard(listingId).catch(() => undefined);
      if (refresh?.facts) {
        setFactVersions((current) => ({ ...current, [listingId]: (current[listingId] ?? 0) + 1 }));
      }
      if (refresh?.conversation) {
        setConversationVersions((current) => ({ ...current, [listingId]: (current[listingId] ?? 0) + 1 }));
      }
    }, 75));
  }, [refreshListingCard]);

  useEffect(() => {
    const stream = openEventStream({
      onConnectionChange: (state) => {
        const wasConnectedBefore = hasConnectedRef.current;
        setRealtimeState(state);
        if (state === "connected") {
          hasConnectedRef.current = true;
          setRealtimeRefreshError(null);
          if (wasConnectedBefore) {
            void refreshRealtimeListings()
              .then(() => {
                const listingIds = visibleListingIdsRef.current;
                setFactVersions((current) => incrementVersions(current, listingIds));
                setConversationVersions((current) => incrementVersions(current, listingIds));
              })
              .catch(() => setRealtimeRefreshError("Saved data could not be refreshed after reconnecting."));
          }
        }
      },
      onEvent: ({ type, payload }) => {
        if (payload.listing_id && type !== "LISTING_MATCHED" && type !== "AGENT_ACTIVITY") {
          scheduleListingRefresh(payload.listing_id, type);
        } else if (type === "LISTINGS_IMPORTED") {
          void refreshRealtimeListings().catch(() => undefined);
        }
      }
    });

    return () => {
      stream.close();
      for (const timer of refreshTimers.current.values()) clearTimeout(timer);
      refreshTimers.current.clear();
      pendingRefreshes.current.clear();
    };
  }, [realtimeGeneration, refreshRealtimeListings, scheduleListingRefresh]);

  const retryRealtime = useCallback(() => {
    setRealtimeRefreshError(null);
    setRealtimeState("connecting");
    setRealtimeGeneration((current) => current + 1);
  }, []);

  return (
    <main className="shell">
      <header className="topbar">
        <div>
          <h1>Rental Finder</h1>
          <p>Synthetic listings and brokers · Offline simulator</p>
        </div>
        <div className="topbarActions">
          <div className="liveStatus" aria-live="polite">
            <span className={`realtimeStatus ${realtimeState}`}>
              {realtimeState === "connected" ? "Live" : realtimeState === "connecting" ? "Reconnecting" : "Offline"}
            </span>
            {importState.status === "loading" ? "Loading approved listings..." : null}
            {importState.status === "error" ? "Approved listing import failed" : null}
            {importState.status === "ready"
              ? `${importState.summary.listing_count} approved listings`
              : null}
          </div>
          <button
            className="demoResetButton"
            type="button"
            onClick={() => void handleDemoReset()}
            disabled={isResettingDemo || importState.status !== "ready" || listingState.status !== "ready"}
          >
            {isResettingDemo ? "Resetting demo..." : "Reset demo (demo only)"}
          </button>
          {resetNotice ? <span className="resetNotice" role="status">{resetNotice}</span> : null}
          {restoredNotice && !resetNotice
            ? <span className="resetNotice" role="status">{restoredNotice}</span>
            : null}
          {resetError ? <span className="resetNotice error" role="alert">{resetError}</span> : null}
        </div>
      </header>
      {importState.status === "ready" && realtimeState !== "connected" ? <div className={`connectionBanner realtime ${realtimeState}`} role={realtimeState === "disconnected" ? "alert" : "status"}>
        <div>
          <strong>{realtimeState === "connecting" ? "Restoring live updates" : "Live updates are offline"}</strong>
          <p>{realtimeState === "connecting" ? "Saved data remains available while the event stream reconnects." : "The current screen may be stale. Reconnect to receive new replies and fact updates."}</p>
          {realtimeRefreshError ? <p className="connectionError">{realtimeRefreshError}</p> : null}
        </div>
        <button type="button" onClick={retryRealtime}>{realtimeState === "connecting" ? "Reconnect now" : "Retry live updates"}</button>
      </div> : null}
      {importState.status === "error" ? <div className="connectionBanner" role="alert">
        <p>{importState.message}</p>
        <button type="button" onClick={() => void loadApprovedListings()}>Retry connection</button>
      </div> : null}
      {demoSessionId ? <NegotiationDemo key={`negotiation-${demoGeneration}`} sessionId={demoSessionId} listings={listingSessionId ? allListings : []} available={importState.status === "ready" && listingState.status === "ready"} /> : null}
      <section className="split">
        {demoSessionId ? (
          <ChatPanel
            key={`chat-${demoGeneration}`}
            importState={importState}
            onSearchResults={handleSearchResults}
            sessionId={demoSessionId}
            followUpListingIds={followUpListingIds}
            onFollowUpCreated={refreshCurrentListings}
          />
        ) : (
          <section className="chatPanel" aria-busy="true">
            <div className="workspaceState">Starting a new chat session...</div>
          </section>
        )}
        <PropertyWorkspace
          key={`workspace-${demoGeneration}`}
          loadState={listingState}
          listings={filteredListings}
          allListings={allListings}
          activeFilter={activeFilter}
          onFilterChange={setActiveFilter}
          selectedListingId={selectedListingId}
          onSelectListing={setSelectedListingId}
          emptyMessage={emptyMessage}
          onRetry={loadApprovedListings}
          sessionId={listingSessionId ?? demoSessionId ?? "SESSION_PENDING"}
          onListingsRefresh={refreshCurrentListings}
          onDemoRepliesApplied={handleDemoRepliesApplied}
          factVersions={factVersions}
          conversationVersions={conversationVersions}
        />
      </section>
    </main>
  );
}

const SESSION_STORAGE_KEY = "rental-finder.session-id";

function createSessionId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return `SESSION_${crypto.randomUUID()}`;
  }
  return `SESSION_${Date.now()}_${Math.random().toString(36).slice(2)}`;
}

/** Reuse this browser's session id so a reload can recover its search. */
function loadSessionId(): string {
  try {
    const stored = window.localStorage.getItem(SESSION_STORAGE_KEY);
    if (stored) return stored;
  } catch {
    // Private-mode browsers throw on storage access; fall back to a fresh id.
  }
  return resetSessionId();
}

function resetSessionId(): string {
  const sessionId = createSessionId();
  try {
    window.localStorage.setItem(SESSION_STORAGE_KEY, sessionId);
  } catch {
    // Without storage the session simply does not survive a reload.
  }
  return sessionId;
}

function incrementVersions(current: Record<string, number>, listingIds: string[]) {
  const updated = { ...current };
  for (const listingId of listingIds) {
    updated[listingId] = (updated[listingId] ?? 0) + 1;
  }
  return updated;
}
