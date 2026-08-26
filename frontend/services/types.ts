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
  status_label: string;
  filter_tags: string[];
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
  status_label: string;
  filter_tags: string[];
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
  validation_errors: string[];
};

export type ImportState =
  | { status: "loading" }
  | { status: "ready"; summary: ImportSummary }
  | { status: "error"; message: string };

export type UserSearchPolicy = {
  area: {
    names: string[];
    max_mrt_minutes: number | null;
  };
  rent: {
    min_monthly: number | null;
    max_monthly: number | null;
    currency: string;
  };
  hard_constraints: {
    cooking_allowed: boolean | null;
  };
  preferences: {
    visitors_allowed: boolean | null;
    utility_fee_known: boolean;
    deposit_amount_visible: boolean;
    additional_room_photos: boolean;
  };
  unknowns_to_ask: string[];
  needs_max_budget: boolean;
};

export type ChatResponse = {
  session_id: string;
  policy: UserSearchPolicy;
  reply: string;
  listings: ListingCard[];
  activity: string[];
};

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  body: string;
};
