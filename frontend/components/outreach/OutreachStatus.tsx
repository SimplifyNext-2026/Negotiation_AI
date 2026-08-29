import { ListingCard } from "../../services/types";
import { formatStatusLabel } from "../../services/displayText";

export function OutreachStatus({ listing }: { listing: ListingCard }) {
  const width = `${Math.round((listing.answer_progress / listing.answer_total) * 100)}%`;
  return (
    <>
      <div className="progress" aria-label={`${listing.answer_progress} of ${listing.answer_total} facts confirmed`}>
        <span style={{ width }} />
      </div>
      <div className="timeline">
        Contact: {formatStatusLabel(listing.status_label)}; {listing.answer_progress}/{listing.answer_total} confirmed; updated {listing.last_updated}
      </div>
    </>
  );
}
