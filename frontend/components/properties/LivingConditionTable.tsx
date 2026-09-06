import { ListingCard, LivingConditionFact } from "../../services/types";
import { formatBackendLabel } from "../../services/displayText";

type FactLoadState =
  | { status: "loading" }
  | { status: "ready"; facts: LivingConditionFact[] }
  | { status: "error"; message: string };

const fallbackRows = [
  ["Cooking", "cooking"],
  ["Visitors", "visitors"],
  ["Utility fee", "utility"],
  ["Laundry", "laundry"],
  ["Fridge", "fridge"],
  ["Shared bathroom", "shared_bathroom"],
  ["Additional photo", "photos_status"]
] as const;

const fieldLabels: Record<string, string> = {
  COOKING_ALLOWED: "Cooking",
  VISITORS_ALLOWED: "Visitors",
  UTILITY_FEE: "Utility fee",
  DEPOSIT_AMOUNT: "Deposit",
  LAUNDRY_FREQUENCY: "Laundry",
  FRIDGE_USAGE: "Fridge",
  SHARED_BATHROOM_COUNT: "Shared bathroom",
  AVAILABILITY: "Availability",
  ADDITIONAL_PHOTO_STATUS: "Additional photo"
};

export function LivingConditionTable({
  listing,
  loadState,
  onRetry,
  onShowSource
}: {
  listing: ListingCard;
  loadState: FactLoadState;
  onRetry: () => void;
  onShowSource: (messageId: string) => void;
}) {
  if (loadState.status === "loading") {
    return <p className="tableState" aria-live="polite">Loading fact evidence...</p>;
  }

  if (loadState.status === "error") {
    return <div className="tableState error" role="alert">
      <strong>Fact evidence could not be loaded.</strong>
      <span>{loadState.message}</span>
      <button type="button" onClick={onRetry}>Retry facts</button>
    </div>;
  }

  const rows = buildRows(listing, loadState.facts);
  return (
    <div className="tableScroller" tabIndex={0} aria-label="Living condition facts">
      <table className="table">
        <thead>
          <tr>
            <th>Fact</th>
            <th>Value</th>
            <th>Normalized</th>
            <th>Status</th>
            <th>Source</th>
            <th>Timestamp</th>
            <th>Confidence</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={`${row.field}-${row.source}-${index}`} className={`factQualityRow ${row.quality}`}>
              <td>{row.label}</td>
              <td>{row.value}</td>
              <td>{row.normalized}</td>
              <td>
                <span className={`factQuality ${row.quality}`}>{row.qualityLabel}</span>
                <small className="factGuidance">{row.status}</small>
              </td>
              <td>
                <span>{row.source}</span>
                {row.sourceMessageId ? (
                  <>
                    <small className="sourceMessageId">Message ID: {row.sourceMessageId}</small>
                    <button className="sourceEvidenceButton" type="button" onClick={() => onShowSource(row.sourceMessageId!)}>
                      View source reply
                    </button>
                  </>
                ) : null}
              </td>
              <td>{row.timestamp}</td>
              <td><span className={`confidenceLabel ${row.confidenceTone}`}>{row.confidence}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function buildRows(listing: ListingCard, facts: LivingConditionFact[]) {
  const factRows = facts.map((fact) => {
    const quality = factQuality(fact);
    return {
      field: fact.field,
      label: fieldLabels[fact.field] ?? formatBackendLabel(fact.field),
      value: displayValue(fact.value),
      normalized: displayValue(fact.normalized_value),
      status: fact.auto_follow_up_pending
        ? "Follow-up sent — waiting for a clearer reply."
        : quality === "missing"
          ? "Missing — no usable answer yet; contact the listing to confirm."
          : quality === "ambiguous"
            ? "Follow-up required — clarify this reply before relying on it."
            : fact.normalized_value === "MONTHLY_ESTIMATE"
              ? "Estimated — usable for comparison, but verify before committing."
              : "Confirmed — clear enough to use in the comparison.",
      quality,
      qualityLabel: quality === "clear" ? "Clear" : quality === "ambiguous" ? "Ambiguous" : "Missing",
      source: fact.source_message_id ? "Broker reply" : formatBackendLabel(fact.source_type),
      sourceMessageId: fact.source_message_id,
      timestamp: fact.verified_at,
      ...confidenceDisplay(fact.confidence)
    };
  });

  const depositRow = {
    field: "DEPOSIT_AMOUNT",
    label: "Deposit",
    value: listing.deposit_amount === null
      ? "Unknown"
      : `${listing.currency} ${listing.deposit_amount.toLocaleString()}`,
    normalized: listing.deposit_basis,
    status: "From listing",
    quality: listing.deposit_amount === null ? "missing" : "clear",
    qualityLabel: listing.deposit_amount === null ? "Missing" : "Clear",
    source: formatBackendLabel("COMPANY_APPROVED_CSV"),
    sourceMessageId: null,
    timestamp: listing.last_updated,
    ...confidenceDisplay(listing.deposit_amount === null ? null : 1)
  };

  if (factRows.length > 0) return [...factRows, depositRow];

  return [
    ...fallbackRows.map(([label, key]) => ({
      field: key,
      label,
      value: listing[key],
      normalized: key === "utility" ? utilityType(listing[key]) : listing[key],
      status: listing[key] === "Unknown" ? "No value is available; contact the listing to confirm." : "Provided by the approved listing.",
      quality: listing[key] === "Unknown" ? "missing" : "clear",
      qualityLabel: listing[key] === "Unknown" ? "Missing" : "Clear",
      source: formatBackendLabel("COMPANY_APPROVED_CSV"),
      sourceMessageId: null,
      timestamp: listing.last_updated,
      ...confidenceDisplay(listing[key] === "Unknown" ? null : 1)
    })),
    depositRow
  ];
}

function factQuality(fact: LivingConditionFact): "clear" | "ambiguous" | "missing" {
  if (displayValue(fact.value) === "Unknown") return "missing";
  if (fact.needs_follow_up || fact.auto_follow_up_pending) return "ambiguous";
  return "clear";
}

function confidenceDisplay(confidence: number | null) {
  if (confidence === null) return { confidence: "Pending", confidenceTone: "pending" };
  const percentage = Math.round(confidence * 100);
  if (confidence >= 0.85) return { confidence: `High (${percentage}%)`, confidenceTone: "high" };
  if (confidence >= 0.65) return { confidence: `Medium (${percentage}%)`, confidenceTone: "medium" };
  return { confidence: `Low (${percentage}%)`, confidenceTone: "low" };
}

function displayValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "Unknown";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return String(value);
}

function utilityType(value: string): string {
  if (value === "Unknown") return "Unknown";
  if (value.includes("/month")) return "Fixed or estimate";
  return "Usage-based or separate";
}
