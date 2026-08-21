import { DemoListing } from "../../services/types";

export function OutreachStatus({ listing }: { listing: DemoListing }) {
  const width = `${Math.round((listing.answer_progress / listing.answer_total) * 100)}%`;
  return (
    <>
      <div className="progress" aria-label={`${listing.answer_progress} of ${listing.answer_total} facts confirmed`}>
        <span style={{ width }} />
      </div>
      <div className="timeline">
        Contact: {listing.status_label} · {listing.answer_progress}/{listing.answer_total} confirmed · {listing.last_updated}
      </div>
    </>
  );
}
