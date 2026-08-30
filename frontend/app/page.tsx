"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChatPanel } from "../components/chat/ChatPanel";
import { PropertyWorkspace } from "../components/properties/PropertyWorkspace";
import { fetchListingCard, fetchListingCards, importSeedListings } from "../services/api";
import type { ListingFilter } from "../services/displayText";
import { DomainEventType, openEventStream, RealtimeConnectionState } from "../services/events";
import {
  ChatResponse,
  DemoRepliesApplyResponse,
  ImportState,
  ListingLoadState
} from "../services/types";

const DEMO_SESSION_ID = "SESSION_001";

export default function Page() {
  const [activeFilter, setActiveFilter] = useState<ListingFilter>("All");
  const [importState, setImportState] = useState<ImportState>({ status: "loading" });
  const [listingState, setListingState] = useState<ListingLoadState>({ status: "loading" });
  const [selectedListingId, setSelectedListingId] = useState<string | null>(null);
  const [emptyMessage, setEmptyMessage] = useState("No approved listings are available.");
  const [listingSessionId, setListingSessionId] = useState<string | null>(null);
  const [followUpListingIds, setFollowUpListingIds] = useState<string[]>([]);
  const [realtimeState, setRealtimeState] = useState<RealtimeConnectionState>("connecting");
  const [factVersions, setFactVersions] = useState<Record<string, number>>({});
  const [conversationVersions, setConversationVersions] = useState<Record<string, number>>({});
  const requestId = useRef(0);
  const listingSessionIdRef = useRef<string | null>(null);
  const refreshTimers = useRef(new Map<string, ReturnType<typeof setTimeout>>());
  const pendingRefreshes = useRef(new Map<string, { facts: boolean; conversation: boolean }>());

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

      const listings = await fetchListingCards();
      if (currentRequest !== requestId.current) return;
      setListingState({ status: "ready", listings });
      setSelectedListingId(listings[0]?.listing_id ?? null);
      setListingSessionId(null);
      setFollowUpListingIds([]);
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
    void loadApprovedListings();

    return () => {
      requestId.current += 1;
    };
  }, [loadApprovedListings]);

  const allListings = listingState.status === "ready" ? listingState.listings : [];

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
    const listings = await fetchListingCards(listingSessionIdRef.current ?? undefined);
    if (currentRequest !== requestId.current) return;
    setListingState({ status: "ready", listings });
    setSelectedListingId((current) => (
      current && listings.some((listing) => listing.listing_id === current)
        ? current
        : listings[0]?.listing_id ?? null
    ));
  }, []);

  const refreshListingCard = useCallback(async (listingId: string) => {
    const listing = await fetchListingCard(listingId);
    setListingState((current) => {
      if (current.status !== "ready") return current;
      const index = current.listings.findIndex((item) => item.listing_id === listingId);
      if (index === -1) return current;
      const listings = [...current.listings];
      listings[index] = { ...listing, rank: current.listings[index].rank };
      return { status: "ready", listings };
    });
  }, []);

  const handleDemoRepliesApplied = useCallback((result: DemoRepliesApplyResponse) => {
    setFollowUpListingIds(result.follow_up_required);
    setFactVersions((current) => incrementVersions(current, result.updated_listings));
    setConversationVersions((current) => incrementVersions(current, result.updated_listings));
  }, []);

  const scheduleListingRefresh = useCallback((listingId: string, eventType: DomainEventType) => {
    const pending = pendingRefreshes.current.get(listingId) ?? { facts: false, conversation: false };
    pending.facts ||= ["MESSAGE_RECEIVED", "FACT_EXTRACTED", "FOLLOW_UP_REQUIRED", "NEW_PHOTO_RECEIVED", "AVAILABILITY_CONFIRMED", "USER_REVIEW_REQUIRED"].includes(eventType);
    pending.conversation ||= ["MESSAGE_SENT", "MESSAGE_RECEIVED", "FOLLOW_UP_REQUIRED"].includes(eventType);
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
      onConnectionChange: setRealtimeState,
      onEvent: ({ type, payload }) => {
        if (payload.listing_id && type !== "LISTING_MATCHED") {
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
  }, [refreshRealtimeListings, scheduleListingRefresh]);

  return (
    <main className="shell">
      <header className="topbar">
        <div>
          <h1>Rental Finder</h1>
          <p>Approved listings workspace</p>
        </div>
        <div className="liveStatus">
          <span className={`realtimeStatus ${realtimeState}`}>
            {realtimeState === "connected" ? "Live" : realtimeState === "connecting" ? "Reconnecting" : "Offline"}
          </span>
          {importState.status === "loading" ? "Loading approved listings..." : null}
          {importState.status === "error" ? "Approved listing import failed" : null}
          {importState.status === "ready"
            ? `${importState.summary.listing_count} approved listings`
            : null}
        </div>
      </header>
      <section className="split">
        <ChatPanel
          importState={importState}
          onSearchResults={handleSearchResults}
          sessionId={DEMO_SESSION_ID}
          followUpListingIds={followUpListingIds}
          onFollowUpCreated={refreshCurrentListings}
        />
        <PropertyWorkspace
          loadState={listingState}
          listings={filteredListings}
          allListings={allListings}
          activeFilter={activeFilter}
          onFilterChange={setActiveFilter}
          selectedListingId={selectedListingId}
          onSelectListing={setSelectedListingId}
          emptyMessage={emptyMessage}
          onRetry={loadApprovedListings}
          sessionId={listingSessionId ?? DEMO_SESSION_ID}
          onListingsRefresh={refreshCurrentListings}
          onDemoRepliesApplied={handleDemoRepliesApplied}
          factVersions={factVersions}
          conversationVersions={conversationVersions}
        />
      </section>
    </main>
  );
}

function incrementVersions(current: Record<string, number>, listingIds: string[]) {
  const updated = { ...current };
  for (const listingId of listingIds) {
    updated[listingId] = (updated[listingId] ?? 0) + 1;
  }
  return updated;
}
