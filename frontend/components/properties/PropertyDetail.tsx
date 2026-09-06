"use client";

import { KeyboardEvent, useEffect, useId, useRef, useState } from "react";

import { createFollowUp, fetchListingFacts } from "../../services/api";
import { ListingCard, LivingConditionFact } from "../../services/types";
import { WhatsAppThread } from "../whatsapp/WhatsAppThread";
import { LivingConditionTable } from "./LivingConditionTable";

type FactLoadState =
  | { status: "loading" }
  | { status: "ready"; facts: LivingConditionFact[] }
  | { status: "error"; message: string };

const DETAIL_TABS = [
  { key: "living", label: "Living Conditions" },
  { key: "whatsapp", label: "Messages" },
  { key: "timeline", label: "Contact Timeline" }
] as const;

type DetailTab = typeof DETAIL_TABS[number]["key"];

export function PropertyDetail({ id, listing, factRefreshVersion, conversationRefreshVersion }: {
  id: string;
  listing: ListingCard;
  factRefreshVersion: number;
  conversationRefreshVersion: number;
}) {
  const [activeDetail, setActiveDetail] = useState<DetailTab>("living");
  const [factState, setFactState] = useState<FactLoadState>({ status: "loading" });
  const [followUpMessage, setFollowUpMessage] = useState<string | null>(null);
  const [followUpError, setFollowUpError] = useState<string | null>(null);
  const [isCreatingFollowUp, setIsCreatingFollowUp] = useState(false);
  const [factRetryVersion, setFactRetryVersion] = useState(0);
  const [highlightedMessageId, setHighlightedMessageId] = useState<string | null>(null);
  const tabListId = useId();
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  useEffect(() => {
    let isCurrent = true;
    setFactState({ status: "loading" });

    fetchListingFacts(listing.listing_id)
      .then((facts) => {
        if (isCurrent) setFactState({ status: "ready", facts });
      })
      .catch((error: unknown) => {
        if (!isCurrent) return;
        const message = error instanceof Error
          ? error.message
          : "Living condition facts could not be loaded";
        setFactState({ status: "error", message });
      });

    return () => {
      isCurrent = false;
    };
  }, [listing.listing_id, factRefreshVersion, factRetryVersion]);

  useEffect(() => {
    setActiveDetail("living");
    setFollowUpMessage(null);
    setFollowUpError(null);
    setHighlightedMessageId(null);
  }, [listing.listing_id]);

  const facts = factState.status === "ready" ? factState.facts : [];
  const needsFollowUp = facts.some((fact) => fact.needs_follow_up && !fact.auto_follow_up_pending);

  async function handleCreateFollowUp() {
    if (!needsFollowUp || isCreatingFollowUp) return;
    setIsCreatingFollowUp(true);
    setFollowUpError(null);
    try {
      const response = await createFollowUp(listing.listing_id);
      setFollowUpMessage(response.message.body);
    } catch (error: unknown) {
      const message = error instanceof Error
        ? error.message
        : "Follow-up could not be created";
      setFollowUpError(message);
    } finally {
      setIsCreatingFollowUp(false);
    }
  }

  function handleTabKeyDown(event: KeyboardEvent<HTMLButtonElement>, currentIndex: number) {
    let nextIndex: number | null = null;

    if (event.key === "ArrowRight") nextIndex = (currentIndex + 1) % DETAIL_TABS.length;
    if (event.key === "ArrowLeft") nextIndex = (currentIndex - 1 + DETAIL_TABS.length) % DETAIL_TABS.length;
    if (event.key === "Home") nextIndex = 0;
    if (event.key === "End") nextIndex = DETAIL_TABS.length - 1;
    if (nextIndex === null) return;

    event.preventDefault();
    const nextTab = DETAIL_TABS[nextIndex];
    setActiveDetail(nextTab.key);
    tabRefs.current[nextIndex]?.focus();
  }

  return (
    <section className="detail" id={id} aria-label={`Details for ${listing.title}`}>
      <div className="tabs" role="tablist" aria-label={`Listing details for ${listing.title}`} aria-orientation="horizontal">
        {DETAIL_TABS.map((tab, index) => {
          const selected = activeDetail === tab.key;
          return (
            <button
              key={tab.key}
              ref={(node) => { tabRefs.current[index] = node; }}
              id={`${tabListId}-${tab.key}-tab`}
              type="button"
              role="tab"
              className={selected ? "active" : undefined}
              aria-selected={selected}
              aria-controls={`${tabListId}-${tab.key}-panel`}
              tabIndex={selected ? 0 : -1}
              onClick={() => setActiveDetail(tab.key)}
              onKeyDown={(event) => handleTabKeyDown(event, index)}
            >
              {tab.label}
            </button>
          );
        })}
      </div>
      <div
        id={`${tabListId}-living-panel`}
        role="tabpanel"
        aria-labelledby={`${tabListId}-living-tab`}
        hidden={activeDetail !== "living"}
        tabIndex={activeDetail === "living" ? 0 : -1}
      >
        {activeDetail === "living" ? <LivingConditionTable
          listing={listing}
          loadState={factState}
          onRetry={() => setFactRetryVersion((current) => current + 1)}
          onShowSource={(messageId) => {
            setHighlightedMessageId(messageId);
            setActiveDetail("timeline");
          }}
        /> : null}
        {activeDetail === "living" && needsFollowUp ? (
          <div className="followUpPanel" role="alert">
            <strong>Review required: ambiguous facts</strong>
            <span>Prepare a focused clarification before relying on these answers.</span>
            <button type="button" onClick={() => void handleCreateFollowUp()} disabled={isCreatingFollowUp}>
              {isCreatingFollowUp ? "Preparing" : "Prepare follow-up"}
            </button>
            {followUpMessage ? <pre>{followUpMessage}</pre> : null}
            {followUpError ? <p role="alert">{followUpError}</p> : null}
          </div>
        ) : null}
      </div>
      <div
        id={`${tabListId}-whatsapp-panel`}
        role="tabpanel"
        aria-labelledby={`${tabListId}-whatsapp-tab`}
        hidden={activeDetail !== "whatsapp"}
        tabIndex={activeDetail === "whatsapp" ? 0 : -1}
      >
        {activeDetail === "whatsapp" ? (
          <WhatsAppThread listingId={listing.listing_id} facts={facts} refreshVersion={conversationRefreshVersion} focusMessageId={highlightedMessageId} />
        ) : null}
      </div>
      <div
        id={`${tabListId}-timeline-panel`}
        role="tabpanel"
        aria-labelledby={`${tabListId}-timeline-tab`}
        hidden={activeDetail !== "timeline"}
        tabIndex={activeDetail === "timeline" ? 0 : -1}
      >
        {activeDetail === "timeline" ? (
          <WhatsAppThread listingId={listing.listing_id} facts={facts} view="timeline" refreshVersion={conversationRefreshVersion} focusMessageId={highlightedMessageId} />
        ) : null}
      </div>
    </section>
  );
}
