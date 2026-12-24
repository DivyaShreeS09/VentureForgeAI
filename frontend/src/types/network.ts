export interface Profile {
  user_id: string;
  name: string;
  roles: string[];
  headline: string;
  bio: string;
  skills: string[];
  expertise: string[];
  interests: string[];
  industries: string[];
  availability: string;
  location: string;
  objectives: string;
  experience: string;
  publications: { title: string; url: string; year: number | null }[];
  listed: boolean;
  verification: string;
  moderator?: boolean;
  reasons?: string[];
}
export type ListingKind = "collaboration" | "research" | "supplier" | "venture_summary";
export interface Listing {
  id: string;
  kind: ListingKind;
  title: string;
  summary: string;
  industries: string[];
  skills: string[];
  location: string;
  details: Record<string, string | number | boolean | string[]>;
  status: "active" | "archived" | "removed";
  demonstration: boolean;
  owner: { user_id: string; name: string };
  verification: string;
}
export type RequestKind = "collaboration" | "mentorship" | "quotation" | "research" | "interest";
export interface NetRequest {
  id: string;
  kind: RequestKind;
  subject: string;
  message: string;
  status: "pending" | "quoted" | "accepted" | "declined" | "withdrawn";
  listing_id: string | null;
  payload: { item?: string; quantity?: number; quote?: { unit_price: number; delivery?: number; lead_time_days?: number | null; note?: string; verified: boolean }; applied_version?: number };
  direction: "sent" | "received";
  other: { user_id: string; name: string };
  unread: number;
  updated_at: string;
}
export interface NetMessage { id: string; mine: boolean; body: string; created_at: string; read: boolean }
export interface Feedback { id: string; strengths: string; concerns: string; next_steps: string; created_at: string; acted_on_at: string | null }
export interface SavedSupplier { listing_id: string; note: string; saved_at: string; listing: Listing | null }
