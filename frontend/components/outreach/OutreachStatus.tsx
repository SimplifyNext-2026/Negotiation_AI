import { ListingCard } from "../../services/types";
import { formatStatusLabel } from "../../services/displayText";

export function OutreachStatus({ listing }: { listing: ListingCard }) {
  const percentage = Math.round((listing.answer_progress / listing.answer_total) * 100);
  const width = `${percentage}%`;
  return (
    <>
      <div
        className="progress"
        role="progressbar"
        aria-label={`Facts confirmed for ${listing.title}`}
        aria-valuemin={0}
        aria-valuemax={listing.answer_total}
        aria-valuenow={listing.answer_progress}
        aria-valuetext={`${listing.answer_progress} of ${listing.answer_total} facts confirmed`}
      >
        <span style={{ width }} />
      </div>
      <div className="timeline">
        Contact: {formatStatusLabel(listing.status_label)}; {listing.answer_progress}/{listing.answer_total} confirmed; updated {listing.last_updated}
      </div>
    </>
  );
}
