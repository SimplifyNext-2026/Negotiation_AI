"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChatPanel } from "../components/chat/ChatPanel";
import { PropertyWorkspace } from "../components/properties/PropertyWorkspace";
import { fetchListingCards, importSeedListings } from "../services/api";
import { ChatResponse, ImportState, ListingLoadState } from "../services/types";

const DEMO_SESSION_ID = "SESSION_001";

export default function Page() {
  const [activeFilter, setActiveFilter] = useState("All");
  const [importState, setImportState] = useState<ImportState>({ status: "loading" });
  const [listingState, setListingState] = useState<ListingLoadState>({ status: "loading" });
  const [selectedListingId, setSelectedListingId] = useState<string | null>(null);
  const [emptyMessage, setEmptyMessage] = useState("No approved listings are available.");
  const [listingSessionId, setListingSessionId] = useState<string | null>(null);
  const [followUpListingIds, setFollowUpListingIds] = useState<string[]>([]);
  const requestId = useRef(0);

  const loadApprovedListings = useCallback(async () => {
    const currentRequest = ++requestId.current;
    setImportState({ status: "loading" });
    setListingState({ status: "loading" });
    setActiveFilter("All");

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

  return (
    <main className="shell">
      <header className="topbar">
        <div>
          <h1>Rental Finder</h1>
          <p>Approved CSV workspace</p>
        </div>
        <div className="liveStatus">
          {importState.status === "loading" ? "Loading approved listings..." : null}
          {importState.status === "error" ? "Approved listing import failed" : null}
          {importState.status === "ready"
            ? `${importState.summary.listing_count} listings - Approved CSV`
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
          onDemoRepliesApplied={setFollowUpListingIds}
        />
      </section>
    </main>
  );
}
