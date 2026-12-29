import type { SetAside } from "./planning";

export interface HomeEntry { title: string; detail: string; to: string; state: string }
export interface HomeSection { title: string; empty: string; entries: HomeEntry[] }
/** One thing saved in a venture: a plan, a design, a search or an assessment. */
export interface HistoryRow { startup_id: string; venture: string; what: string; version: number | null; detail: string; at: string; to: string }
export interface RoleHome { role: string; sections: HomeSection[] }

export type EvidenceRecord = "venture" | "finance" | "procurement" | "location" | "research" | "readiness" | "design" | "execution";
export interface EvidenceDetails { description: string; source: string; dated: string | null; record: EvidenceRecord; record_ref: string }
export interface EvidenceItem extends EvidenceDetails {
  id: string; filename: string; media_type: string; size: number;
  uploaded_by: string | null; uploaded_by_id: string | null; created_at: string;
}
export interface EvidenceList { items: EvidenceItem[]; max_bytes: number; accepted: string }

export interface PatentDocument {
  number: string; title: string; stage: "application" | "granted" | "utility_model" | "not_stated"; stage_note: string;
  kind_code: string; country: string; year: string; application_number: string; application_date: string;
  applicant: string; inventors: string[]; abstract: string; url: string; mentions?: string[];
}
export interface SearchPage { name: string; url: string }
export interface PatentSearch {
  query: string; documents: PatentDocument[]; total_matches: number; retrieved_at: string; stale: boolean;
  set_aside?: SetAside[];
  source: string; limitations: string; search_elsewhere: SearchPage[];
}

export interface LevelClaim { met: boolean[]; note: string; links: string[] }
export interface ReadinessDoc { technology: string; levels: Record<string, LevelClaim> }
export interface ReadinessLevel {
  level: number; title: string; criteria: string[]; met: boolean[]; helpful_evidence: string; files: number;
  claimed: boolean; supported: boolean; missing: string[];
}
export interface ReadinessView {
  saved: { version: number; created_at: string } | null;
  document: ReadinessDoc;
  assessment: { supported_level: number; claimed_level: number; next: ReadinessLevel | null; levels: ReadinessLevel[]; note: string };
}

export interface ReviewPack {
  finance: {
    plan_version: number; as_of: string;
    capital: { total: number };
    unit_economics?: { price_per_unit: number; contribution_per_unit: number | null };
    break_even?: { available: boolean; units_per_month?: number; reason?: string };
    assumptions: { working_capital_months: number; ramp_months: number; monthly_growth: number; tax_rate: number; note: string };
    sources: { user_entered: number; quote: number; estimate: number };
  } | null;
  evidence: { id: string; filename: string; size: number; description: string; source: string; dated: string | null }[];
  note: string;
}

export type CheckupStatus = "ok" | "recorded" | "watch" | "gap" | "not_started";
export interface CheckupItem {
  area: string;
  status: CheckupStatus;
  found: string;
  why: string;
  based_on: string;
  next: string;
  tab: string;
}
