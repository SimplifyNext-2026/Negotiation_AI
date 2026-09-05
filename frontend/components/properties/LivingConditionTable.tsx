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
  loadState
}: {
  listing: ListingCard;
  loadState: FactLoadState;
}) {
  if (loadState.status === "loading") {
    return <p className="tableState">Loading backend facts...</p>;
  }

  if (loadState.status === "error") {
    return <p className="tableState error" role="alert">{loadState.message}</p>;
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
          {rows.map((row) => (
            <tr key={`${row.field}-${row.source}`} className={row.needsFollowUp ? "followUpRow" : undefined}>
              <td>{row.label}</td>
              <td>{row.value}</td>
              <td>{row.normalized}</td>
              <td>{row.status}</td>
              <td>{row.source}</td>
              <td>{row.timestamp}</td>
              <td>{row.confidence}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function buildRows(listing: ListingCard, facts: LivingConditionFact[]) {
  const factRows = facts.map((fact) => ({
    field: fact.field,
    label: fieldLabels[fact.field] ?? formatBackendLabel(fact.field),
    value: displayValue(fact.value),
    normalized: displayValue(fact.normalized_value),
    status: fact.auto_follow_up_pending ? "Estimate requested automatically" : fact.needs_follow_up ? "Follow-up required" : fact.normalized_value === "MONTHLY_ESTIMATE" ? "Estimated" : "Confirmed",
    source: fact.source_message_id
      ? `${formatBackendLabel(fact.source_type)} ${fact.source_message_id}`
      : formatBackendLabel(fact.source_type),
    timestamp: fact.verified_at,
    confidence: fact.confidence.toFixed(2),
    needsFollowUp: fact.needs_follow_up
  }));

  const depositRow = {
    field: "DEPOSIT_AMOUNT",
    label: "Deposit",
    value: listing.deposit_amount === null
      ? "Unknown"
      : `${listing.currency} ${listing.deposit_amount.toLocaleString()}`,
    normalized: listing.deposit_basis,
    status: "From listing",
    source: formatBackendLabel("COMPANY_APPROVED_CSV"),
    timestamp: listing.last_updated,
    confidence: "1.00",
    needsFollowUp: false
  };

  if (factRows.length > 0) return [...factRows, depositRow];

  return [
    ...fallbackRows.map(([label, key]) => ({
      field: key,
      label,
      value: listing[key],
      normalized: key === "utility" ? utilityType(listing[key]) : listing[key],
      status: listing[key] === "Unknown" ? "Unknown" : "From listing",
      source: formatBackendLabel("COMPANY_APPROVED_CSV"),
      timestamp: listing.last_updated,
      confidence: listing[key] === "Unknown" ? "Pending" : "1.00",
      needsFollowUp: false
    })),
    depositRow
  ];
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
