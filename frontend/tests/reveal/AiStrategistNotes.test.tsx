import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { describe, expect, it } from "vitest";
import type { ComponentProps } from "react";
import { LanguageProvider } from "../../src/context/LanguageContext";
import { AiStrategistNotes } from "../../src/components/reveal/AiStrategistNotes";
import type { BusinessPlan } from "../../src/types/api";

function renderNotes(props: ComponentProps<typeof AiStrategistNotes>) {
  return render(
    <LanguageProvider>
      <AiStrategistNotes {...props} />
    </LanguageProvider>,
  );
}

const ITEMS = [
  { domain: "risk_mitigation", category: "inference", text: "Repeat purchase rate is the real risk here, not footfall." },
  { domain: "growth_experiment", category: "experiment_suggestion", text: "Run a 10-day kiosk test near the college gate." },
  { domain: "pricing_rationale", category: "market_assumption", text: "A ₹40 juice price assumes typical student pocket money." },
];

function buildPlanWithFallbackSignals(overrides: Partial<BusinessPlan> = {}): BusinessPlan {
  return {
    business_plan_version: "v1",
    track: "physical_local",
    business_type_label: "Restaurant / Food & Beverage",
    current_stage_label: "Idea",
    next_stage_label: "Pilot",
    key_constraint: "limited_money",
    founder_situation: null,
    location_context: null,
    recurring_revenue_model_appropriate: false,
    business_path: { headline: "Here is your path from idea to launch.", recommendation: "Start lean." },
    blueprint: { target_customer: "Students", problem_or_need: "n/a", recommended_starting_model: "n/a", sales_channel: "n/a" },
    why_this_could_work: [],
    what_to_check: [],
    what_you_need: { to_buy: [], to_learn: [], to_arrange: [], people_services: [], compliance_note: "" },
    money_plan: {
      available_capital: { amount: null, currency: null, context: null },
      launch_feasibility: "needs_more_cost_info",
      launch_feasibility_text: "n/a",
      budget_allocation: { available: false, reason: "n/a", smallest_starting_plan: [], smallest_starting_plan_note: "n/a" },
      revenue_formula: { available: false, formula_description: "n/a", missing_inputs: [], message: "n/a" },
      break_even: { available: false, text: "n/a" },
    },
    do_this_first: [
      { action: "Spend 2-3 peak periods observing footfall.", why: "Confirms real demand first.", done: "You have a daily footfall estimate." },
      { action: "Talk to 10 potential customers.", why: "Validates willingness to pay.", done: "10 real conversations happened." },
      { action: "Test one simple version of the offer.", why: "Cheapest way to learn before committing.", done: "You have real reactions to a real offer." },
    ],
    roadmap: [],
    checklist: { validate: [], people_to_contact: [], documents_permissions: [], tools_suppliers: [], marketing_launch: [] },
    risks: [
      { risk: "You haven't confirmed this problem is real yet", why_it_matters: "No repeat, costly problem confirmed.", what_you_can_do_now: "Interview target users before committing scope." },
    ],
    strategic_question: "Does this actually work?",
    evidence_summary: { confirmed_facts: [], key_assumptions: [] },
    strategic_bottleneck: { label: "Proving enough people actually want this (demand)" },
    ...overrides,
  } as BusinessPlan;
}

describe("AiStrategistNotes", () => {
  it("shows the honest static fallback only when there is truly no AI content AND no business_plan signal to build from", () => {
    const { container } = renderNotes({ items: [], plan: null });
    expect(container.querySelector("#section-ai-strategist")).not.toBeNull();
    expect(screen.getByText(/Additional AI strategic insights are unavailable for this analysis/)).toBeInTheDocument();
    const text = container.textContent ?? "";
    for (const forbidden of ["quota", "Gemini", "Ollama", "error", "exception", "429", "503"]) {
      expect(text.toLowerCase()).not.toContain(forbidden.toLowerCase());
    }
  });

  it("builds a dynamic, structured fallback from the venture's own business_plan when the AI provider returned no advice", () => {
    renderNotes({ items: [], plan: buildPlanWithFallbackSignals() });
    expect(screen.getByText("Best next step")).toBeInTheDocument();
    expect(screen.getByText("Spend 2-3 peak periods observing footfall.")).toBeInTheDocument();
    expect(screen.getByText("Biggest problem to solve")).toBeInTheDocument();
    expect(screen.getByText("Proving enough people actually want this (demand)")).toBeInTheDocument();
    expect(screen.getByText("What to do this week")).toBeInTheDocument();
    expect(screen.getByText("Talk to 10 potential customers.")).toBeInTheDocument();
    expect(screen.getByText("Watch out for")).toBeInTheDocument();
    expect(screen.getByText(/You haven't confirmed this problem is real yet/)).toBeInTheDocument();
    // Never the old static apology once real fallback content exists.
    expect(screen.queryByText(/Additional AI strategic insights are unavailable/)).not.toBeInTheDocument();
  });

  it("shows every item's text and its epistemic-status label, not just the raw domain", () => {
    renderNotes({ items: ITEMS, plan: null });
    expect(screen.getByText(ITEMS[0].text)).toBeInTheDocument();
    expect(screen.getByText(ITEMS[1].text)).toBeInTheDocument();
    expect(screen.getByText(ITEMS[2].text)).toBeInTheDocument();
    expect(screen.getByText("Experiment")).toBeInTheDocument();
    expect(screen.getByText("Assumption")).toBeInTheDocument();
    expect(screen.getByText("Inference")).toBeInTheDocument();
  });

  it("renders as its own top-level section (id=section-ai-strategist), not a hidden sub-block", () => {
    const { container } = renderNotes({ items: ITEMS, plan: null });
    expect(container.querySelector("#section-ai-strategist")).not.toBeNull();
  });

  it("never drops an item even if its domain isn't in the briefing map", () => {
    renderNotes({ items: [{ domain: "some_future_domain", category: "inference", text: "A brand-new kind of advice." }], plan: null });
    expect(screen.getByText("A brand-new kind of advice.")).toBeInTheDocument();
  });

  it("has no accessibility violations", async () => {
    const { container } = renderNotes({ items: ITEMS, plan: null });
    expect(await axe(container)).toHaveNoViolations();
  });
});
