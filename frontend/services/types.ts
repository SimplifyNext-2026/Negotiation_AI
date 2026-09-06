import type { ListingStatusLabel } from "./displayText";

export type DemoListing = {
  listing_id: string;
  title: string;
  source_url: string;
  photo: string;
  monthly_rent: number;
  deposit_amount: number;
  deposit_basis: string;
  address: string;
  nearest_mrt: string;
  mrt_minutes: number;
  room_type: string;
  bathrooms: number;
  cooking: string;
  visitors: string;
  utility: string;
  laundry: string;
  fridge: string;
  shared_bathroom: string;
  photos_status: string;
  contact_name: string;
  answer_progress: number;
  answer_total: number;
  last_updated: string;
  status_label: ListingStatusLabel;
  filter_tags: ListingStatusLabel[];
  score: number;
  reasons: string[];
};

export type ListingCard = {
  rank: number;
  listing_id: string;
  title: string;
  source_url: string;
  photo: string | null;
  monthly_rent: number;
  currency: string;
  deposit_amount: number | null;
  deposit_basis: string;
  address: string;
  nearest_mrt: string;
  mrt_minutes: number | null;
  room_type: string;
  bathrooms: number | null;
  cooking: string;
  visitors: string;
  utility: string;
  laundry: string;
  fridge: string;
  shared_bathroom: string;
  photos_status: string;
  contact_name: string;
  answer_progress: number;
  answer_total: number;
  last_updated: string;
  status_label: ListingStatusLabel;
  filter_tags: ListingStatusLabel[];
  score: number;
  reasons: string[];
};

export type ListingLoadState =
  | { status: "loading" }
  | { status: "ready"; listings: ListingCard[] }
  | { status: "error"; message: string };

export type ImportSummary = {
  status: "ready" | "partial";
  import_id: string;
  row_count: number;
  valid_row_count: number;
  invalid_row_count: number;
  listing_count: number;
  contact_count: number;
  consent_count: number;
  consents_attached: boolean;
  validation_errors: RowValidationError[];
};

export type RowValidationError = {
  row_number: number;
  field: string;
  code: string;
  message: string;
};

export type ImportState =
  | { status: "loading" }
  | { status: "ready"; summary: ImportSummary }
  | { status: "error"; message: string };

export type UserSearchPolicy = {
  area: {
    names: string[];
    mrt_names: string[];
    max_mrt_minutes: number | null;
  };
  rent: {
    min_monthly: number | null;
    max_monthly: number | null;
    currency: string;
  };
  hard_constraints: {
    cooking_allowed: boolean | null;
    visitors_allowed: boolean | null;
    furnished: boolean | null;
    min_bedrooms: number | null;
    min_bathrooms: number | null;
  };
  preferences: {
    visitors_allowed: boolean | null;
    utility_fee_known: boolean;
    deposit_amount_visible: boolean;
    additional_room_photos: boolean;
  };
  room_type: "COMMON_ROOM" | "MASTER_ROOM" | "STUDIO" | null;
  move_in_date: string | null;
  lease_duration_months: number | null;
  unknowns_to_ask: string[];
  warnings: string[];
  needs_max_budget: boolean;
};

export type ChatResponse = {
  session_id: string;
  policy: UserSearchPolicy;
  reply: string;
  listings: ListingCard[];
  activity: string[];
};

export type SentOutreach = {
  listing_id: string;
  outreach: {
    outreach_id: string;
    listing_id: string;
    contact_id: string;
    channel: string;
    status: string;
    questions_sent: number;
    questions_answered: number;
    last_message_at: string | null;
    follow_up_required: boolean;
    follow_up_reason: string | null;
  };
  delivery: {
    message_id: string;
    status: string;
    channel: string;
    body: string;
  };
};

export type OutreachStartResponse = {
  sent: SentOutreach[];
  failed: Array<{
    listing_id: string;
    outreach: SentOutreach["outreach"];
    error_code: string;
    message: string;
  }>;
  blocked: string[];
  no_consent: string[];
  waiting: string[];
};

export type DemoRepliesApplyResponse = {
  applied_count: number;
  applied: string[];
  skipped: string[];
  updated_listings: string[];
  follow_up_required: string[];
};

export type DemoResetResponse = {
  demo_only: true;
  import_summary: ImportSummary;
  demo_replies: DemoRepliesApplyResponse | null;
};

export type LivingConditionFact = {
  fact_id: string;
  listing_id: string;
  field: string;
  value: unknown;
  normalized_value: unknown | null;
  source_type: string;
  source_message_id: string | null;
  confidence: number;
  verified_at: string;
  needs_follow_up: boolean;
  auto_follow_up_pending?: boolean;
};

export type ConversationMessage = {
  message_id: string | null;
  sender: "Agent" | "Contact";
  direction: "outbound" | "inbound";
  body: string;
  message_type: string | null;
  created_at: string | null;
  channel: string | null;
  source_fact_ids: string[];
};

export type FollowUpResponse = {
  listing_id: string;
  message: {
    sender: string;
    body: string;
    type: string;
    created_at: string;
  };
  follow_up_count: number;
};

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  body: string;
};
