import { useMemo } from "react";

import { ListingCard, ListingLoadState } from "../../services/types";
import { PropertyCard } from "./PropertyCard";
import { PropertyDetail } from "./PropertyDetail";

export function PropertyWorkspace({
  loadState,
  listings,
  allListings,
  activeFilter,
  onFilterChange,
  selectedListingId,
  onSelectListing,
  emptyMessage,
  onRetry
}: {
  loadState: ListingLoadState;
  listings: ListingCard[];
  allListings: ListingCard[];
  activeFilter: string;
  onFilterChange: (filter: string) => void;
  selectedListingId: string | null;
  onSelectListing: (listingId: string) => void;
  emptyMessage: string;
  onRetry: () => void;
}) {
  const filters = useMemo(() => [
    "All",
    ...Array.from(new Set(allListings.flatMap((listing) => [
      listing.status_label,
      ...listing.filter_tags
    ]))).filter(Boolean)
  ], [allListings]);
  const selected = listings.find((listing) => listing.listing_id === selectedListingId) ?? listings[0];

  let workspaceContent;
  if (loadState.status === "loading") {
    workspaceContent = (
      <div className="workspaceState" aria-live="polite" aria-busy="true">
        <strong>Loading approved listings…</strong>
        <span>Preparing card data from the backend.</span>
      </div>
    );
  } else if (loadState.status === "error") {
    workspaceContent = (
      <div className="workspaceState error" role="alert">
        <strong>Listings could not be loaded</strong>
        <span>{loadState.message}</span>
        <button type="button" onClick={onRetry}>Try again</button>
      </div>
    );
  } else if (allListings.length === 0) {
    workspaceContent = (
      <div className="workspaceState" aria-live="polite">
        <strong>No listings to show</strong>
        <span>{emptyMessage}</span>
      </div>
    );
  } else if (listings.length === 0) {
    workspaceContent = (
      <div className="workspaceState" aria-live="polite">
        <strong>No listings match this filter</strong>
        <span>Choose another live status or return to All.</span>
      </div>
    );
  } else {
    workspaceContent = listings.map((listing) => (
      <div key={listing.listing_id}>
        <PropertyCard
          listing={listing}
          selected={listing.listing_id === selected?.listing_id}
          onSelect={() => onSelectListing(listing.listing_id)}
        />
        {listing.listing_id === selected?.listing_id ? <PropertyDetail listing={listing} /> : null}
      </div>
    ));
  }

  return (
    <section className="workspace">
      <div className="workspaceHeader">
        <h2>Property Workspace</h2>
        <div className="filters">
          {filters.map((filter) => (
            <button
              key={filter}
              className={`filter ${activeFilter === filter ? "active" : ""}`}
              type="button"
              onClick={() => onFilterChange(filter)}
            >
              {filter}
            </button>
          ))}
        </div>
      </div>
      <div className="workspaceScroll">
        {workspaceContent}
      </div>
    </section>
  );
}
