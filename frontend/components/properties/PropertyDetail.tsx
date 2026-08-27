"use client";

import { useEffect, useState } from "react";

import { createFollowUp, fetchListingFacts } from "../../services/api";
import { ListingCard, LivingConditionFact } from "../../services/types";
import { WhatsAppThread } from "../whatsapp/WhatsAppThread";
import { LivingConditionTable } from "./LivingConditionTable";

type FactLoadState =
  | { status: "loading" }
  | { status: "ready"; facts: LivingConditionFact[] }
  | { status: "error"; message: string };

export function PropertyDetail({ listing }: { listing: ListingCard }) {
  const [factState, setFactState] = useState<FactLoadState>({ status: "loading" });
  const [followUpMessage, setFollowUpMessage] = useState<string | null>(null);
  const [followUpError, setFollowUpError] = useState<string | null>(null);
  const [isCreatingFollowUp, setIsCreatingFollowUp] = useState(false);

  useEffect(() => {
    let isCurrent = true;
    setFactState({ status: "loading" });
    setFollowUpMessage(null);
    setFollowUpError(null);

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
  }, [listing.listing_id]);

  const facts = factState.status === "ready" ? factState.facts : [];
  const needsFollowUp = facts.some((fact) => fact.needs_follow_up);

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

  return (
    <section className="detail">
      <div className="tabs">
        <button>Overview</button>
        <button>Photos</button>
        <button>Living Conditions</button>
        <button>WhatsApp</button>
        <button>Source</button>
      </div>
      <LivingConditionTable listing={listing} loadState={factState} />
      {needsFollowUp ? (
        <div className="followUpPanel">
          <strong>Follow-up required</strong>
          <button type="button" onClick={() => void handleCreateFollowUp()} disabled={isCreatingFollowUp}>
            {isCreatingFollowUp ? "Preparing" : "Prepare follow-up"}
          </button>
          {followUpMessage ? <pre>{followUpMessage}</pre> : null}
          {followUpError ? <p role="alert">{followUpError}</p> : null}
        </div>
      ) : null}
      <h2 style={{ marginTop: 16 }}>WhatsApp</h2>
      <WhatsAppThread />
    </section>
  );
}
