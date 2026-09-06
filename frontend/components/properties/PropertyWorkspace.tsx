import { useMemo, useState } from "react";

import { applyDemoReplies, startOutreach } from "../../services/api";
import { formatStatusLabel, type ListingFilter } from "../../services/displayText";
import {
  DemoRepliesApplyResponse,
  ListingCard,
  ListingLoadState,
  OutreachStartResponse
} from "../../services/types";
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
  onRetry,
  sessionId,
  onListingsRefresh,
  onDemoRepliesApplied,
  factVersions,
  conversationVersions
}: {
  loadState: ListingLoadState;
  listings: ListingCard[];
  allListings: ListingCard[];
  activeFilter: ListingFilter;
  onFilterChange: (filter: ListingFilter) => void;
  selectedListingId: string | null;
  onSelectListing: (listingId: string) => void;
  emptyMessage: string;
  onRetry: () => void;
  sessionId: string;
  onListingsRefresh: () => Promise<void>;
  onDemoRepliesApplied: (result: DemoRepliesApplyResponse) => void;
  factVersions: Record<string, number>;
  conversationVersions: Record<string, number>;
}) {
  const [isStartingOutreach, setIsStartingOutreach] = useState(false);
  const [isApplyingReplies, setIsApplyingReplies] = useState(false);
  const [outreachResult, setOutreachResult] = useState<OutreachStartResponse | null>(null);
  const [replyResult, setReplyResult] = useState<DemoRepliesApplyResponse | null>(null);
  const [outreachError, setOutreachError] = useState<string | null>(null);
  const filters = useMemo<ListingFilter[]>(() => [
    "All",
    ...Array.from(new Set(allListings.flatMap((listing) => [
      listing.status_label,
      ...listing.filter_tags
    ]))).filter(Boolean)
  ], [allListings]);
  const selected = listings.find((listing) => listing.listing_id === selectedListingId) ?? listings[0];
  const selectedIds = selected ? [selected.listing_id] : [];
  const topCandidateIds = listings.slice(0, 5).map((listing) => listing.listing_id);
  const outreachStage = isStartingOutreach
    ? { tone: "processing", title: "Sending outreach", detail: "The agent is contacting the selected listings." }
    : isApplyingReplies
      ? { tone: "processing", title: "Processing replies", detail: "New replies are being linked to facts and evidence." }
      : replyResult?.follow_up_required.length
        ? { tone: "review", title: "Review required", detail: `${replyResult.follow_up_required.length} listing${replyResult.follow_up_required.length === 1 ? " needs" : "s need"} clarification.` }
        : replyResult?.applied_count
          ? { tone: "complete", title: "Replies processed", detail: "Confirmed facts are ready to compare." }
          : outreachResult?.waiting.length
            ? { tone: "waiting", title: "Waiting for replies", detail: `${outreachResult.waiting.length} contact${outreachResult.waiting.length === 1 ? " is" : "s are"} still pending.` }
            : outreachResult?.sent.length
              ? { tone: "waiting", title: "Outreach sent", detail: "Messages were sent; apply demo replies or wait for realtime updates." }
              : { tone: "ready", title: "Ready for outreach", detail: "Select a listing or contact the top five matches." };

  async function contactListings(listingIds: string[]) {
    if (listingIds.length === 0 || isStartingOutreach) return;

    setIsStartingOutreach(true);
    setOutreachError(null);
    try {
      const result = await startOutreach(sessionId, listingIds);
      setOutreachResult(result);
      await onListingsRefresh();
    } catch (error: unknown) {
      const message = error instanceof Error
        ? error.message
        : "Outreach could not be started";
      setOutreachError(message);
    } finally {
      setIsStartingOutreach(false);
    }
  }

  async function handleApplyDemoReplies() {
    if (isApplyingReplies) return;

    setIsApplyingReplies(true);
    setOutreachError(null);
    try {
      const result = await applyDemoReplies();
      setReplyResult(result);
      onDemoRepliesApplied(result);
      await onListingsRefresh();
    } catch (error: unknown) {
      const message = error instanceof Error
        ? error.message
        : "Demo replies could not be applied";
      setOutreachError(message);
    } finally {
      setIsApplyingReplies(false);
    }
  }

  let workspaceContent;
  if (loadState.status === "loading") {
    workspaceContent = (
      <div className="workspaceState" aria-live="polite" aria-busy="true">
        <strong>Loading approved listings...</strong>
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
    workspaceContent = listings.map((listing) => {
      const detailId = `listing-${listing.listing_id}-details`;
      return (
        <div key={listing.listing_id}>
          <PropertyCard
            listing={listing}
            selected={listing.listing_id === selected?.listing_id}
            detailId={detailId}
            onSelect={() => onSelectListing(listing.listing_id)}
          />
          {listing.listing_id === selected?.listing_id ? (
            <PropertyDetail
              id={detailId}
              listing={listing}
              factRefreshVersion={factVersions[listing.listing_id] ?? 0}
              conversationRefreshVersion={conversationVersions[listing.listing_id] ?? 0}
            />
          ) : null}
        </div>
      );
    });
  }

  return (
    <section className="workspace" aria-labelledby="property-workspace-title">
      <div className="workspaceHeader">
        <div className="workspaceTitleRow">
          <h2 id="property-workspace-title">Property Workspace</h2>
          <div className="outreachControls">
            <button
              type="button"
              onClick={() => void contactListings(topCandidateIds)}
              disabled={loadState.status !== "ready" || topCandidateIds.length === 0 || isStartingOutreach || isApplyingReplies}
            >
              {isStartingOutreach ? "Sending outreach..." : "Contact top 5"}
            </button>
            <button
              type="button"
              onClick={() => void handleApplyDemoReplies()}
              disabled={loadState.status !== "ready" || isStartingOutreach || isApplyingReplies}
            >
              {isApplyingReplies ? "Processing replies..." : "Apply demo replies"}
            </button>
            <button
              className="primary"
              type="button"
              onClick={() => void contactListings(selectedIds)}
              disabled={loadState.status !== "ready" || selectedIds.length === 0 || isStartingOutreach || isApplyingReplies}
            >
              Contact selected
            </button>
          </div>
        </div>
        <div className={`stageBanner workspaceStage ${outreachStage.tone}`} aria-live="polite">
          <span className="stageDot" aria-hidden="true" />
          <div><strong>{outreachStage.title}</strong><span>{outreachStage.detail}</span></div>
        </div>
        {outreachError ? (
          <p className="outreachNotice error" role="alert">{outreachError}</p>
        ) : null}
        {outreachResult ? (
          <p className="outreachNotice" aria-live="polite">
            {outreachResult.sent.length} sent; {outreachResult.failed.length} failed; {outreachResult.waiting.length} waiting; {outreachResult.no_consent.length} no consent; {outreachResult.blocked.length} blocked
          </p>
        ) : null}
        {replyResult ? (
          <p className="outreachNotice" aria-live="polite">
            {replyResult.applied_count} replies applied; {replyResult.follow_up_required.length} need follow-up; {replyResult.skipped.length} skipped
          </p>
        ) : null}
        <div className="filters">
          {filters.map((filter) => (
            <button
              key={filter}
              className={`filter ${activeFilter === filter ? "active" : ""}`}
              type="button"
              aria-pressed={activeFilter === filter}
              onClick={() => onFilterChange(filter)}
            >
              {formatStatusLabel(filter)}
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
