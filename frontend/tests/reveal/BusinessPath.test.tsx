import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { describe, expect, it } from "vitest";
import { LanguageProvider } from "../../src/context/LanguageContext";
import { BusinessPath } from "../../src/components/reveal/BusinessPath";
import type { BusinessPlan } from "../../src/types/api";

function renderBusinessPath(plan: BusinessPlan) {
  return render(
    <LanguageProvider>
      <BusinessPath plan={plan} />
    </LanguageProvider>,
  );
}

const BASE_PLAN: BusinessPlan = {
  business_plan_version: "v1",
  track: "physical_local",
  business_type_label: "Restaurant / Food & Beverage",
  current_stage_label: "Idea",
  next_stage_label: "Pilot",
  key_constraint: null,
  founder_situation: null,
  location_context: "Chennai, Tamil Nadu",
  recurring_revenue_model_appropriate: false,
  business_path: { headline: "Here is your path from idea to launch.", recommendation: "Start small." },
  blueprint: { target_customer: "College students", problem_or_need: "Fresh juice near campus", recommended_starting_model: "A lean pilot", sales_channel: "In-person" },
  why_this_could_work: [],
  what_to_check: [],
  what_you_need: { to_buy: [], to_learn: [], to_arrange: [], people_services: [], compliance_note: "" },
  money_plan: {
    available_capital: { amount: null, currency: null, context: null },
    launch_feasibility: "needs_more_cost_info",
    launch_feasibility_text: "",
    budget_allocation: { available: false, reason: "", smallest_starting_plan: [], smallest_starting_plan_note: "" },
    revenue_formula: { available: false, formula_description: "", missing_inputs: [], message: "" },
    break_even: { available: false, text: "" },
  },
  do_this_first: [],
  roadmap: [],
  checklist: { validate: [], people_to_contact: [], documents_permissions: [], tools_suppliers: [], marketing_launch: [] },
  risks: [],
  strategic_question: "Will enough people actually pay for this at this location before you commit to a full build-out?",
  evidence_summary: { confirmed_facts: ["You've already shown strong evidence here."], key_assumptions: ["Your differentiation isn't proven yet"] },
  strategic_bottleneck: { key: "demand", label: "Demand — proving enough people actually want this" },
};

describe("BusinessPath", () => {
  it("shows the venture's strategic question as its own callout", () => {
    renderBusinessPath(BASE_PLAN);
    expect(screen.getByText("Your core strategic question right now")).toBeInTheDocument();
    expect(screen.getByText(BASE_PLAN.strategic_question)).toBeInTheDocument();
  });

  it("shows the primary strategic bottleneck with its own plain-language explanation card", () => {
    renderBusinessPath(BASE_PLAN);
    expect(screen.getByText("What's actually holding you back right now")).toBeInTheDocument();
    expect(screen.getByText(/Demand — proving enough people actually want this/)).toBeInTheDocument();
  });

  it("shows the fuller recommendation text — the hero now shows only a short verdict instead", () => {
    // Part 1 (short, powerful top summary): the hero paragraph (ExecutiveCommandCenter) now shows
    // a short `short_verdict` sentence instead of the full `business_path.recommendation` text —
    // that fuller planning text moved here, so it's still shown in full somewhere, just not twice.
    renderBusinessPath(BASE_PLAN);
    expect(screen.getByText(BASE_PLAN.business_path.recommendation)).toBeInTheDocument();
  });

  it("shows confirmed facts and a single biggest open question, not a duplicate risk list", () => {
    renderBusinessPath(BASE_PLAN);
    expect(screen.getByText("What's already confirmed")).toBeInTheDocument();
    expect(screen.getByText("Your biggest open question")).toBeInTheDocument();
    expect(screen.getByText("Your differentiation isn't proven yet")).toBeInTheDocument();
    expect(screen.getByText("See the full risk breakdown ↓")).toBeInTheDocument();
  });

  it("has no accessibility violations", async () => {
    const { container } = renderBusinessPath(BASE_PLAN);
    expect(await axe(container)).toHaveNoViolations();
  });
});
