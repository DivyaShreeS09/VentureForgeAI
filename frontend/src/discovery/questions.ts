/** The seven discovery questions: their options, what may be chosen together, and how a draft
 * becomes the structured answers the backend stores (backend/app/schemas/discovery.py). */
import type { Budget, Discovery, MarketEvidence } from "../types/api";

export type Option = readonly [code: string, label: string, icon: string];
type ListField = "customers" | "operating" | "resources" | "priorities" | "goals";

export const VENTURE_TYPES: readonly Option[] = [
  ["physical_business", "A physical business", "home"],
  ["physical_product", "A physical product", "product"],
  ["digital_product", "A digital product or software", "software"],
  ["service", "A service-based business", "account"],
  ["marketplace", "A marketplace or platform", "network"],
  ["research", "A research or deep-tech venture", "research"],
];
export const TYPE_CHOICES: readonly Option[] = [
  ...VENTURE_TYPES,
  ["combination", "A combination of these", "ventures"],
  ["different", "Something different", "spark"],
  ["unsure", "Not sure yet", "about"],
];
export const STAGES: readonly Option[] = [
  ["exploring", "Exploring possible ideas", "search"],
  ["idea", "I have an idea", "spark"],
  ["validating", "Validating my idea", "checkup"],
  ["building", "Building a prototype or MVP", "design"],
  ["launching", "Preparing to launch", "execution"],
  ["operating", "Already operating", "home"],
  ["expanding", "Expanding an existing business", "finance"],
  ["unsure", "Not sure yet", "about"],
];
export const CUSTOMERS: readonly Option[] = [
  ["consumers", "Individual consumers", "account"],
  ["businesses", "Businesses and professionals", "procurement"],
  ["education", "Students and educational institutions", "research"],
  ["government", "Government or public institutions", "home"],
  ["communities", "Communities and nonprofit organizations", "network"],
  ["multiple", "Multiple customer groups", "ventures"],
  ["other", "Someone else", "spark"],
  ["unsure", "Not sure yet", "about"],
];
export const OPERATING: readonly Option[] = [
  ["online", "Entirely online", "software"],
  ["premises", "Physical premises", "home"],
  ["mobile", "Mobile or on-site operations", "location"],
  ["manufacturing", "Manufacturing or production", "product"],
  ["hybrid", "Hybrid: online and physical", "design"],
  ["partners", "Through partners or distributors", "network"],
  ["other", "Another operating model", "spark"],
  ["unsure", "Not sure yet", "about"],
];
export const LOCATION_NEEDS: readonly Option[] = [
  ["in_mind", "I have a location in mind", "location"],
  ["comparing", "Comparing multiple locations", "ventures"],
  ["find", "Help me find a suitable location", "search"],
  ["flexible", "Location is flexible", "network"],
  ["unsure", "Not sure yet", "about"],
];
export const COVERAGE: readonly Option[] = [
  ["local", "Local or regional", "location"],
  ["nationwide", "Nationwide", "home"],
  ["international", "International", "network"],
  ["specific", "A specific geographical market", "search"],
  ["unsure", "Not sure yet", "about"],
];
export const RESOURCES: readonly Option[] = [
  ["savings", "Personal savings or committed funding", "finance"],
  ["team", "Team or co-founders", "network"],
  ["equipment", "Equipment or infrastructure", "procurement"],
  ["technology", "Existing technology or prototype", "software"],
  ["investors", "Investors or funding partners", "account"],
  ["expertise", "Industry knowledge or connections", "research"],
  ["other", "Other resources", "spark"],
  ["nothing", "Nothing yet", "plus"],
  ["unsure", "Not sure yet", "about"],
];
export const PRIORITIES: readonly Option[] = [
  ["find_idea", "Find or refine a viable idea", "spark"],
  ["understand_market", "Understand customers and competitors", "search"],
  ["evaluate_costs", "Evaluate costs and feasibility", "finance"],
  ["design", "Design a product or business space", "design"],
  ["build", "Build a prototype or software", "software"],
  ["find_partners", "Find suppliers, partners or funding", "network"],
  ["launch", "Prepare a launch strategy", "execution"],
  ["grow", "Grow an existing venture", "checkup"],
  ["other", "Something different", "chat"],
  ["unsure", "Not sure yet", "about"],
];
export const GOALS: readonly Option[] = [
  ["side_business", "A sustainable side business", "history"],
  ["full_time", "An independent full-time business", "home"],
  ["scalable", "A scalable startup", "finance"],
  ["research_led", "A research-led innovation", "research"],
  ["impact", "Social or environmental impact", "network"],
  ["multi_market", "Expansion into multiple markets", "location"],
  ["explore", "Explore opportunities before deciding", "search"],
  ["other", "Something different", "spark"],
  ["unsure", "Not sure yet", "about"],
];

export const QUESTIONS = [
  "What are you looking to build?",
  "What stage are you currently at?",
  "Who are you looking to serve?",
  "Where and how will your venture operate?",
  "What are you working with financially?",
  "What is your immediate priority?",
  "What are you aiming to achieve?",
] as const;

/** Bounds of the budget choices in each currency; the last one means "and above". */
export const BUDGET_BOUNDS: Record<string, number[]> = {
  INR: [0, 10_000, 50_000, 200_000, 1_000_000, 5_000_000, 10_000_000],
  USD: [0, 500, 2_500, 10_000, 50_000, 250_000, 1_000_000],
  EUR: [0, 500, 2_500, 10_000, 50_000, 250_000, 1_000_000],
  GBP: [0, 500, 2_000, 8_000, 40_000, 200_000, 800_000],
};
export const SYMBOL: Record<string, string> = { INR: "₹", USD: "$", EUR: "€", GBP: "£" };

export function money(amount: number, currency: string): string {
  if (currency === "INR" && amount >= 10_000_000) return `₹${amount / 10_000_000} crore`;
  if (currency === "INR" && amount >= 100_000) return `₹${amount / 100_000} lakh`;
  return `${SYMBOL[currency] ?? `${currency} `}${amount.toLocaleString(currency === "INR" ? "en-IN" : "en-US")}`;
}

export interface Draft {
  name: string;
  description: string;
  answers: Discovery;
}

export const EMPTY: Draft = {
  name: "",
  description: "",
  answers: {
    venture_type: null, venture_types: [], venture_type_other: "", has_idea: true, stage: null,
    customers: [], customers_other: "", operating: [], operating_other: "",
    location_need: null, locations: [], coverage: null, coverage_other: "",
    budget: null, resources: [], resources_other: "",
    priorities: [], priorities_other: "", goals: [], goals_other: "",
  },
};

const ALONE = ["unsure", "nothing"];

/** A list after one of its options is pressed. "Not sure yet" and "Nothing yet" stand alone, and
 * "entirely online" cannot stand beside a place customers or staff go to. */
export function toggled(chosen: string[], code: string): string[] {
  if (chosen.includes(code)) return chosen.filter((x) => x !== code);
  if (ALONE.includes(code)) return [code];
  const clash = code === "online" ? ["premises", "hybrid"] : code === "premises" || code === "hybrid" ? ["online"] : [];
  return [...chosen.filter((x) => !ALONE.includes(x) && !clash.includes(x)), code];
}

const has = (list: string[], ...codes: string[]) => codes.some((c) => list.includes(c));
export const asksPlace = (a: Discovery) => has(a.operating, "premises", "hybrid", "manufacturing");
export const asksCoverage = (a: Discovery) => has(a.operating, "online", "hybrid", "partners");

const typesOf = (a: Discovery) => (a.venture_type === "combination" ? a.venture_types : [a.venture_type ?? ""]);

/** The options for a question with the ones that usually fit the earlier answers first. Nothing
 * is taken away: an unusual venture can still choose anything. */
export function ordered(options: readonly Option[], a: Discovery): Option[] {
  const types = typesOf(a);
  const likely =
    options === OPERATING
      ? [
          ...(has(types, "digital_product", "marketplace") ? ["online"] : []),
          ...(has(types, "physical_product") ? ["manufacturing", "partners"] : []),
          ...(has(types, "service") ? ["mobile", "online"] : []),
          ...(has(types, "physical_business") ? ["premises", "hybrid"] : []),
        ]
      : options === PRIORITIES
        ? { exploring: ["find_idea", "understand_market"], operating: ["grow", "find_partners"], expanding: ["grow", "find_partners"], building: ["build", "design"], launching: ["launch", "find_partners"] }[a.stage ?? ""] ?? []
        : [];
  const rank = (o: Option) => (likely.includes(o[0]) ? likely.indexOf(o[0]) : likely.length);
  return [...options].sort((x, y) => rank(x) - rank(y));
}

const word = (options: readonly Option[], code: string | null) => options.find(([c]) => c === code)?.[1] ?? "";
const words = (options: readonly Option[], codes: string[], other: string) =>
  codes.filter((c) => c !== "unsure").map((c) => (c === "other" && other.trim() ? other.trim() : word(options, c)));

export function budgetWords(b: Budget | null): string {
  if (!b || b.kind === "unsure") return "";
  if (b.kind === "none") return "No initial budget: exploring free options";
  if (b.kind === "flexible") return "Flexible: depends on feasibility";
  const low = money(b.minimum ?? 0, b.currency);
  if (b.kind === "amount") return low;
  if (b.maximum == null) return `Above ${low}`;
  return b.minimum ? `${low} – ${money(b.maximum, b.currency)}` : `Under ${money(b.maximum, b.currency)}`;
}

export interface Row { label: string; values: string[]; standing: "confirmed" | "preference" | "assumption" | "open"; step: number }

/** Every answer as it will be used, with what is a fact, what is a wish and what is still open. */
export function rows(a: Discovery): Row[] {
  const row = (step: number, label: string, values: string[], standing: Row["standing"]): Row => {
    const said = values.filter(Boolean);
    return { step, label, values: said, standing: said.length ? standing : "open" };
  };
  const one = (options: readonly Option[], code: string | null) => (code === "unsure" ? "" : word(options, code));
  const type = a.venture_type === "combination" ? a.venture_types.map((c) => word(VENTURE_TYPES, c))
    : [a.venture_type === "different" ? a.venture_type_other.trim() : one(TYPE_CHOICES, a.venture_type)];
  return [
    row(0, "What it is", type, "confirmed"),
    row(1, "Stage", [one(STAGES, a.stage)], "confirmed"),
    row(2, "Customers", words(CUSTOMERS, a.customers, a.customers_other), a.stage === "operating" || a.stage === "expanding" ? "confirmed" : "assumption"),
    row(3, "How it operates", words(OPERATING, a.operating, a.operating_other), "confirmed"),
    ...(asksPlace(a) ? [row(3, "Location", a.locations.length ? a.locations.map((p) => p.label) : [one(LOCATION_NEEDS, a.location_need)], a.location_need === "in_mind" ? "confirmed" as const : "preference" as const)] : []),
    ...(asksCoverage(a) ? [row(3, "Market reach", [a.coverage === "specific" ? a.coverage_other.trim() : one(COVERAGE, a.coverage)], "preference")] : []),
    row(4, "Startup budget", [budgetWords(a.budget)], "preference"),
    row(4, "Resources", words(RESOURCES, a.resources, a.resources_other), "confirmed"),
    row(5, "Priorities", words(PRIORITIES, a.priorities, a.priorities_other), "preference"),
    row(6, "Aim", words(GOALS, a.goals, a.goals_other), "preference"),
  ];
}

/** The answers without anything left behind by a question that is no longer asked. */
export function clean(d: Draft): Discovery {
  const a = d.answers;
  const place = asksPlace(a);
  const named = place && (a.location_need === "in_mind" || a.location_need === "comparing");
  return {
    ...a,
    venture_types: a.venture_type === "combination" ? a.venture_types : [],
    has_idea: d.description.trim().length >= MIN_DESCRIPTION,
    location_need: place ? a.location_need : null,
    locations: named ? a.locations.filter((p) => p.label.trim().length > 1).slice(0, a.location_need === "in_mind" ? 1 : 4) : [],
    coverage: asksCoverage(a) ? a.coverage : null,
  };
}

export const MIN_DESCRIPTION = 10;

/** What the venture is described as: the founder's words or, without any, their choices. */
export function descriptionOf(d: Draft): string {
  const own = d.description.trim();
  if (own.length >= MIN_DESCRIPTION) return own;
  const said = rows(clean(d)).filter((r) => r.standing !== "open" && ["What it is", "Stage", "Customers", "How it operates", "Aim"].includes(r.label));
  return said.length ? said.map((r) => `${r.label}: ${r.values.join(", ")}.`).join(" ") : "Exploring what to build. Nothing is decided yet.";
}

const OLD_TYPES: Record<string, string> = { physical_local: "physical_business", digital_product: "digital_product", physical_product: "physical_product", service: "service", hybrid: "combination", unsure: "unsure" };
const OLD_STAGES: Record<string, string> = { "Just an idea": "idea", Validating: "validating", Building: "building", "Early customers": "operating", Growing: "expanding" };

/** The answers of a venture saved before these questions existed, as far as they carry over. */
export function fromEvidence(evidence: MarketEvidence): Discovery {
  if (evidence.discovery) return { ...EMPTY.answers, ...evidence.discovery };
  const amount = evidence.available_capital_amount;
  return {
    ...EMPTY.answers,
    venture_type: OLD_TYPES[evidence.founder_declared_business_type ?? ""] ?? null,
    stage: OLD_STAGES[evidence.startup_stage ?? ""] ?? null,
    customers: evidence.customer_type ? ["other"] : [],
    customers_other: evidence.customer_type ?? "",
    budget: amount == null ? null
      : amount === 0 ? { kind: "none", currency: evidence.available_capital_currency ?? "INR" }
        : { kind: "amount", currency: evidence.available_capital_currency ?? "INR", minimum: amount, maximum: amount },
  };
}

export type { ListField };
