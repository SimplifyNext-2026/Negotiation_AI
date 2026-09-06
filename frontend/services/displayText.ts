export const LISTING_STATUS_LABELS = {
  IMPORTED: "Imported",
  VALIDATED: "Validated",
  MATCHED: "Matches",
  OUTREACH_READY: "Outreach ready",
  READY: "Outreach ready",
  CONTACTING: "Contacting",
  WAITING_FOR_REPLY: "Waiting for reply",
  REPLIED: "Information received",
  PARTIALLY_CONFIRMED: "Partially confirmed",
  INFORMATION_COMPLETE: "Information complete",
  AVAILABLE_CONFIRMED: "Available confirmed",
  USER_REVIEW: "Needs user review",
  FOLLOW_UP_REQUIRED: "Needs user review",
  INVALID_DATA: "Invalid data",
  NO_CONSENT: "No consent",
  NO_REPLY: "No reply",
  NOT_AVAILABLE: "Not available",
  AMBIGUOUS_REPLY: "Ambiguous reply",
  ARCHIVED: "Archived",
  FAILED: "Outreach failed"
} as const;

export type ListingStatusLabel = typeof LISTING_STATUS_LABELS[keyof typeof LISTING_STATUS_LABELS];
export type ListingFilter = ListingStatusLabel | "All";

const SPECIAL_BACKEND_LABELS: Record<string, string> = {
  ...LISTING_STATUS_LABELS,
  ACCEPTED: "Accepted",
  SENT: "Sent",
  DELIVERED: "Delivered",
  READ: "Read",
  UNKNOWN: "Unknown",
  COMPANY_APPROVED_CSV: "Approved CSV",
  SIMULATOR: "Demo mode",
  FOLLOW_UP: "Follow-up"
};

export function formatStatusLabel(value: string): string {
  const cleanValue = value.trim();
  if (!cleanValue) return "Unknown";

  const backendName = cleanValue.toUpperCase().replace(/[\s-]+/g, "_");
  return SPECIAL_BACKEND_LABELS[backendName] ?? cleanValue;
}

export function formatBackendLabel(value: string): string {
  const cleanValue = value.trim();
  if (!cleanValue) return "Unknown";

  const specialLabel = SPECIAL_BACKEND_LABELS[cleanValue.toUpperCase()];
  if (specialLabel) return specialLabel;
  if (!/^[A-Z0-9_]+$/.test(cleanValue)) return cleanValue;

  const words = cleanValue.toLowerCase().replaceAll("_", " ");
  return words[0].toUpperCase() + words.slice(1);
}
