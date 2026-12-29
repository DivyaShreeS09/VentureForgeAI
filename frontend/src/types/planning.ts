/** Shapes of the finance, procurement, location and publication endpoints. */

export type CostSource = "user_entered" | "quote" | "estimate";

export interface CostLine {
  name: string;
  amount: number;
  essential: boolean;
  source: CostSource;
  from_procurement?: boolean;
}

export type RevenueModel = "sale" | "subscription" | "service";

export interface FinanceInputs {
  revenue_model?: RevenueModel;
  /** What is counted, in the plural: "benches", "clinics". */
  sold_as?: string;
  one_time_costs: CostLine[];
  monthly_fixed_costs: CostLine[];
  price_per_unit: number | null;
  variable_cost_per_unit: number;
  units_per_month: number | null;
  opening_cash: number;
  /** True when the founder entered the amount, so that a 0 means none rather than unknown. */
  opening_cash_confirmed?: boolean;
  working_capital_months: number;
  emergency_reserve_months: number;
  tax_rate: number;
  horizon_months: number;
  ramp_months: number;
  start_fraction: number;
  monthly_growth: number;
  other_variable_share: number;
}

export interface FinanceDocument {
  inputs: FinanceInputs;
  include_procurement: boolean;
}

export interface MonthRow {
  month: number;
  units: number;
  revenue: number;
  operating_profit: number;
  cash_at_end: number;
}

export interface ScenarioFlow {
  months: MonthRow[];
  lowest_cash: number;
  lowest_cash_month: number;
  cash_runs_out_in_month: number | null;
  setup_cost_recovered_in_month: number | null;
}

export interface FinanceResult {
  missing_inputs: string[];
  capital: {
    total: number;
    one_time_costs: number;
    working_capital: number;
    emergency_reserve: number;
    /** Null: funding not yet confirmed. */
    available: number | null;
    surplus_or_shortfall: number | null;
    /** Some costs are not entered, so the total is only part of what is needed. */
    provisional?: boolean;
    monthly_fixed_costs?: number;
  };
  unit_economics?: { price_per_unit: number; variable_cost_per_unit: number; fee_share: number; fee_per_unit: number; contribution_per_unit: number; contribution_margin: number };
  cost_lines?: { one_time: CostLine[]; monthly: CostLine[] };
  words?: { model: RevenueModel; volume: string; each: string };
  planned_units?: number | null;
  assumptions?: { working_capital_months: number; emergency_reserve_months: number; tax_rate: number; ramp_months: number; start_fraction: number; monthly_growth: number; scenario_factors: Record<string, number> };
  break_even?: { available: boolean; units_per_month?: number; revenue_per_month?: number; reason?: string };
  cash_flow?: Record<"conservative" | "expected" | "optimistic", ScenarioFlow>;
  sensitivity?: {
    parameter: string;
    change: number;
    cash_at_end_of_horizon: number;
    difference_from_expected: number;
  }[];
  fit_to_budget?: {
    fits: boolean;
    needed_after: number;
    still_short_by: number;
    short_by?: number;
    reduce_first?: { name: string; amount: number; from_procurement: boolean }[];
    steps: { action: string; saves: number; reduces_safety_margin?: boolean }[];
  };
  steady_month?: { revenue: number; variable_costs: number; fixed_costs: number; left: number };
  cost_sources: { note: string };
  procurement_included?: { one_time: number; monthly: number; needs_a_quote: string[]; for_one_unit?: boolean; counted_twice: { cost: string; item: string }[] };
}

export interface VersionInfo {
  version: number;
  created_at: string;
  summary: string;
}

export interface PlanView<D, R> {
  saved: VersionInfo | null;
  document: D;
  result: R;
  summary: string;
  versions: VersionInfo[];
}

export type OptionKind = "new" | "used" | "rent";

export interface ProcurementOption {
  kind: OptionKind;
  unit_price: number;
  deposit: number;
  delivery: number;
  supplier: string;
  source: CostSource;
}

export interface ProcurementItem {
  name: string;
  quantity: number;
  essential: boolean;
  options: ProcurementOption[];
  chosen: OptionKind | null;
}

export interface ProcurementDocument {
  items: ProcurementItem[];
  horizon_months: number;
}

export interface ProcurementResult {
  items: {
    name: string;
    chosen: { kind: OptionKind; upfront: number; monthly: number; source: CostSource } | null;
    chosen_by: string | null;
    rent_vs_buy: { reading: string } | null;
  }[];
  totals: { one_time: number; monthly: number; essential_one_time: number; optional_one_time: number; goods: number; delivery: number; deposit: number };
  needs_a_quote: string[];
  note: string;
}

export type Role = "competitors" | "substitutes" | "complements" | "demand" | "access" | "suppliers";

export interface Signals {
  competitors: string[];
  substitutes: string[];
  complements: string[];
  demand: string[];
  access: string[];
  suppliers: string[];
}

export interface AreaSpec {
  label: string;
  /** Words to look up, unless the exact point is already known. */
  query?: { text: string };
  lat?: number;
  lon?: number;
}

export type AccessibilityNeed = "wheelchair" | "accessible_toilet" | "tactile_paving";
export interface Preferences {
  travel_from: string;
  max_travel_km: number | null;
  max_transport_m: number | null;
  accessibility: AccessibilityNeed[];
}

export interface LocationRequest {
  areas: AreaSpec[];
  radius_m: number;
  signals: Signals;
  weights: Partial<Record<Role, number>>;
  competitor_notes: Record<string, string>;
  preferences?: Preferences;
}

export interface PreferenceCheck { preference: string; status: "met" | "not_met" | "unknown"; evidence: string }

export interface Competitor {
  id: string;
  name: string;
  categories: string[];
  distance_m: number;
  address: string;
  website: string;
  opening_hours: string;
  osm_url: string;
  lat: number;
  lon: number;
  /** Absent in searches saved before listings from a second source were added. */
  source?: string;
  confidence?: string;
  matched_by_name?: boolean;
  price_note: { text: string; source: string } | null;
}

export interface LocationArea {
  label: string;
  resolved: { method: string; matched?: string; ambiguous?: boolean; alternatives?: string[] };
  profile: {
    radius_m: number;
    area: { lat: number; lon: number };
    roles: Record<string, { count: number; to_check?: number; nearest: { name: string; distance_m: number } | null }>;
    coverage: { places_found: number; named_share: number | null };
    warnings: string[];
    freshness: { retrieved_at: string; data_as_of: string | null; stale: boolean; truncated: boolean };
  };
  competitors: Competitor[];
  /** The nearest ones outside the radius, when it holds none. */
  beyond?: Competitor[];
  preferences?: PreferenceCheck[];
  places: { id: string; name: string; lat: number; lon: number; roles: string[]; categories: string[] }[];
}

export interface LocationResult {
  areas: LocationArea[];
  comparison: {
    areas: { label: string; score: number; rank: number | null; explanation: string }[];
    method: string;
    note: string;
  };
  errors: { area: string; kind: string; message: string }[];
  attribution: string;
  limitations: string[];
}

export interface SavedSearchSummary {
  name: string;
  version: number;
  saved_at: string;
  outdated: boolean;
  age_days: number;
}

export interface SavedSearch extends SavedSearchSummary {
  request: LocationRequest;
  snapshot: LocationResult;
}

export interface PlaceCategory {
  id: string;
  label: string;
}

export interface Publication {
  openalex_id: string;
  title: string;
  year: number | null;
  doi: string | null;
  authors: string[];
  venue: string;
  kind: string;
  peer_review_note: string;
  cited_by: number;
  url: string;
  /** Search words its title contains. */
  mentions?: string[];
}

/** A result about another meaning of the words, with the reason it is not shown. */
export interface SetAside { title: string; url: string; reason: string }

export interface PublicationSearch {
  query: string;
  set_aside?: SetAside[];
  publications: Publication[];
  total_matches: number;
  retrieved_at: string;
  stale: boolean;
  license_note: string;
  limitations: string;
}

/** Where a statement comes from: the same seven words everywhere in the product. */
export type Basis = "calculation" | "source" | "user" | "unverified" | "assumption" | "suggestion" | "unknown";

/** `link` is a workspace tab, or a web address for a source. */
export interface Statement { text: string; basis: Basis; detail: string; link: string }
export interface BlueprintBlock { title: string; statements: Statement[]; empty: string; tab: string }

export type DemandStatus = "untested" | "heard" | "activity" | "unclear" | "against" | "interest" | "paid";
export interface NextAct { title: string; why: string; done_when: string; tab: string; record_from: string | null }
/** Where a venture stands: one reading of its records, shared by every page that speaks of it. */
export interface Position {
  direction: { key: "describe" | "test" | "rethink" | "fund" | "proceed"; title: string; reasons: Statement[]; changes_if: string };
  demand: { status: DemandStatus; title: string; found: Statement[]; does_not_show: string };
  money: { status: "unknown" | "unconfirmed" | "incomplete" | "short" | "covered"; text: string; provisional: boolean };
  next: NextAct;
  then: NextAct[];
  stages: { key: "understand" | "validate" | "design" | "money" | "launch"; state: "done" | "started" | "open"; tab: string }[];
  unresolved: { key: string; text: string; detail: string; tab: string; critical: boolean }[];
  alternatives: Statement[];
  progress: { tasks_done: number; tasks: number; outcomes: number; milestones_done: number; milestones: number };
  evidence: { tests: number; remarks: number; files: number; sources: number; areas: number };
}
export interface RoadmapStage { title: string; due: string; tasks: { title: string; priority: string; status: string; due: string; after: string[] }[] }
export interface DeckSlide { title: string; lines: Statement[]; written?: boolean }
export interface BlueprintDocument {
  /** Absent in versions saved before these existed. */
  roadmap?: RoadmapStage[];
  deck?: DeckSlide[];
  position?: Position;
  studios?: string[];
  name: string;
  description: string;
  kind: string;
  stage: string;
  figures: (FinanceResult["capital"] & { break_even_units: number | null; volume?: string }) | null;
  tasks: { done: number; total: number };
  milestones: { id: string; title: string; due: string | null; tasks: number; done: number; percent: number | null }[];
  sections: { id: string; title: string; blocks: BlueprintBlock[] }[];
}
export interface BlueprintView {
  document: BlueprintDocument;
  basis: Partial<Record<Basis, number>>;
  introduction: string;
  assessment_id: string | null;
  versions: { version: number; created_at: string; summary: string }[];
  /** The records have moved on since the last saved version. */
  changed: boolean;
}
export interface BlueprintVersion {
  document: BlueprintDocument;
  basis: Partial<Record<Basis, number>>;
  introduction: string;
  version: number;
  created_at: string;
}

/** A publication or patent the founder kept from Research. */
export interface KeptSource { title: string; url: string; origin: string; year: number | null; note: string; bears_on?: "" | "demand" | "price" | "design" | "rules" | "competition"; stance?: "" | "supports" | "against"; kept_on?: string | null }
