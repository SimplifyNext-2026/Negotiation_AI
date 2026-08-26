"use client";

import { useEffect, useMemo, useState } from "react";
import { ChatPanel } from "../components/chat/ChatPanel";
import { PropertyWorkspace } from "../components/properties/PropertyWorkspace";
import { importSeedListings } from "../services/api";
import { demoListings } from "../services/demoData";
import { ImportState } from "../services/types";

export default function Page() {
  const [activeFilter, setActiveFilter] = useState("All");
  const [importState, setImportState] = useState<ImportState>({ status: "loading" });
  const [selectedListingId, setSelectedListingId] = useState<string | null>(demoListings[0]?.listing_id ?? null);

  useEffect(() => {
    let active = true;

    importSeedListings()
      .then((summary) => {
        if (active) setImportState({ status: "ready", summary });
      })
      .catch((error: unknown) => {
        if (!active) return;
        const message = error instanceof Error ? error.message : "Approved listing import failed";
        setImportState({ status: "error", message });
      });

    return () => {
      active = false;
    };
  }, []);

  const filteredListings = useMemo(() => {
    if (activeFilter === "All") return demoListings;
    return demoListings.filter((listing) => listing.status_label === activeFilter || listing.filter_tags.includes(activeFilter));
  }, [activeFilter]);

  return (
    <main className="shell">
      <header className="topbar">
        <div>
          <h1>Rental Finder</h1>
          <p>Approved CSV workspace</p>
        </div>
        <div className="liveStatus">
          {importState.status === "loading" ? "Loading approved listings…" : null}
          {importState.status === "error" ? "Approved listing import failed" : null}
          {importState.status === "ready"
            ? `${importState.summary.listing_count} listings · Approved CSV`
            : null}
        </div>
      </header>
      <section className="split">
        <ChatPanel importState={importState} />
        <PropertyWorkspace
          listings={filteredListings}
          allListings={demoListings}
          activeFilter={activeFilter}
          onFilterChange={setActiveFilter}
          selectedListingId={selectedListingId}
          onSelectListing={setSelectedListingId}
        />
      </section>
    </main>
  );
}
