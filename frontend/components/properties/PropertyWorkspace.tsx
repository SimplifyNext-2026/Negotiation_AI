import { DemoListing } from "../../services/types";
import { PropertyCard } from "./PropertyCard";
import { PropertyDetail } from "./PropertyDetail";

const filters = [
  "All",
  "Matches",
  "Contacting",
  "Waiting for reply",
  "Information complete",
  "Available confirmed",
  "Needs user review",
  "Not available"
];

export function PropertyWorkspace({
  listings,
  allListings,
  activeFilter,
  onFilterChange,
  selectedListingId,
  onSelectListing
}: {
  listings: DemoListing[];
  allListings: DemoListing[];
  activeFilter: string;
  onFilterChange: (filter: string) => void;
  selectedListingId: string | null;
  onSelectListing: (listingId: string) => void;
}) {
  const selected = allListings.find((listing) => listing.listing_id === selectedListingId) ?? listings[0];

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
        {listings.map((listing) => (
          <div key={listing.listing_id}>
            <PropertyCard
              listing={listing}
              selected={listing.listing_id === selected?.listing_id}
              onSelect={() => onSelectListing(listing.listing_id)}
            />
            {listing.listing_id === selected?.listing_id ? <PropertyDetail listing={listing} /> : null}
          </div>
        ))}
      </div>
    </section>
  );
}
