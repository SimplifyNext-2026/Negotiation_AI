import { ExternalLink } from "lucide-react";
import { DemoListing } from "../../services/types";
import { OutreachStatus } from "../outreach/OutreachStatus";
import { PhotoCarousel } from "./PhotoCarousel";

export function PropertyCard({
  listing,
  selected,
  onSelect
}: {
  listing: DemoListing;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <article className={`card ${selected ? "selected" : ""}`}>
      <div onClick={onSelect} role="button" tabIndex={0} onKeyDown={(event) => event.key === "Enter" && onSelect()}>
        <PhotoCarousel listing={listing} />
        <div className="cardBody">
          <div className="cardTitle">
            <h3>{listing.title}</h3>
            <div className="score">{listing.score}/100</div>
          </div>
          <div className="price">
            S${listing.monthly_rent.toLocaleString()} / month · Deposit S${listing.deposit_amount.toLocaleString()}
          </div>
          <div className="meta">
            {listing.address} · {listing.mrt_minutes} min to {listing.nearest_mrt}
            <br />
            {listing.room_type} · {listing.bathrooms} bathroom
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
          <div className="reason">{listing.reasons.join(" · ")}</div>
          <div className="actions">
            <button type="button">Details</button>
            <a href={listing.source_url} target="_blank" rel="noreferrer">
              <button type="button">
                <ExternalLink size={14} /> Open listing
              </button>
            </a>
          </div>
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
