import { ExternalLink } from "lucide-react";
import { ListingCard } from "../../services/types";
import { OutreachStatus } from "../outreach/OutreachStatus";
import { PhotoCarousel } from "./PhotoCarousel";

export function PropertyCard({
  listing,
  selected,
  detailId,
  onSelect
}: {
  listing: ListingCard;
  selected: boolean;
  detailId: string;
  onSelect: () => void;
}) {
  const titleId = `listing-${listing.listing_id}-title`;
  const currencyLabel = listing.currency === "SGD" ? "S$" : `${listing.currency} `;
  const depositLabel = listing.deposit_amount === null
    ? "Deposit unknown"
    : `Deposit ${currencyLabel}${listing.deposit_amount.toLocaleString()}`;
  const mrtLabel = listing.mrt_minutes === null
    ? `Distance to ${listing.nearest_mrt} unknown`
    : `${listing.mrt_minutes} min to ${listing.nearest_mrt}`;
  const bathroomLabel = listing.bathrooms === null
    ? "Bathroom count unknown"
    : `${listing.bathrooms} bathroom${listing.bathrooms === 1 ? "" : "s"}`;

  return (
    <article className={`card ${selected ? "selected" : ""}`} aria-labelledby={titleId}>
      <PhotoCarousel listing={listing} />
      <div className="cardBody">
        <div className="cardTitle">
          <h3 id={titleId}>#{listing.rank} {listing.title}</h3>
          <div className="score" aria-label={`Match score ${listing.score} out of 100`}>{listing.score}/100</div>
        </div>
        <div className="price">
          {currencyLabel}{listing.monthly_rent.toLocaleString()} / month; {depositLabel}
        </div>
        <div className="meta">
          {listing.address}; {mrtLabel}
          <br />
          {listing.room_type}; {bathroomLabel}
        </div>
        <div className="facts">
          <Fact label="Cooking" value={listing.cooking} />
          <Fact label="Visitors" value={listing.visitors} />
          <Fact label="Utility" value={listing.utility} />
          <Fact label="Laundry" value={listing.laundry} />
          <Fact label="Fridge" value={listing.fridge} />
          <Fact label="Bathroom" value={listing.shared_bathroom} />
          <Fact label="Photos" value={listing.photos_status} />
          <Fact label="Contact" value={listing.contact_name} />
        </div>
        <OutreachStatus listing={listing} />
        <div className="reason">
          {listing.reasons.length > 0
            ? listing.reasons.join("; ")
            : "Ranked from approved listing data"}
        </div>
        <div className="actions">
          <button
            type="button"
            aria-controls={detailId}
            aria-expanded={selected}
            aria-label={`View details for ${listing.title}`}
            onClick={onSelect}
          >
            {selected ? "Details shown" : "View details"}
          </button>
          <a
            className="buttonLink"
            href={listing.source_url}
            target="_blank"
            rel="noreferrer"
            aria-label={`Open listing for ${listing.title} in a new tab`}
          >
            <ExternalLink size={14} aria-hidden="true" focusable="false" /> Open listing
          </a>
        </div>
      </div>
    </article>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="fact">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}
