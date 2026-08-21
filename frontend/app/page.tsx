"use client";

import { useMemo, useState } from "react";
import { ChatPanel } from "../components/chat/ChatPanel";
import { PropertyWorkspace } from "../components/properties/PropertyWorkspace";
import { demoListings } from "../services/demoData";

export default function Page() {
  const [activeFilter, setActiveFilter] = useState("All");
  const [selectedListingId, setSelectedListingId] = useState<string | null>(demoListings[0]?.listing_id ?? null);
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
        <div className="liveStatus">50 listings · Live simulator</div>
      </header>
      <section className="split">
        <ChatPanel />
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
