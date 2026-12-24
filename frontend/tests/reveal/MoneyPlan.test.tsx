import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { describe, expect, it } from "vitest";
import { LanguageProvider } from "../../src/context/LanguageContext";
import { MoneyPlan } from "../../src/components/reveal/MoneyPlan";
import type { BusinessPlan } from "../../src/types/api";

function renderMoneyPlan(plan: BusinessPlan) {
  return render(
    <LanguageProvider>
      <MoneyPlan plan={plan} />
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
    launch_feasibility_text: "Add how much you have available to start with to see a feasibility read.",
    budget_allocation: {
      available: false,
      reason: "You haven't shared a budget yet, so here's what starting small, medium, and more established actually looks like for this kind of business.",
      smallest_starting_plan: [
        { tier: "Lean test", range: "₹3,000–₹8,000", description: "A pop-up or stall trial run." },
        { tier: "Small launch", range: "₹15,000–₹40,000", description: "Basic owned equipment and a small stock." },
        { tier: "More established setup", range: "₹60,000 and above", description: "A fixed location and full equipment." },
      ],
      smallest_starting_plan_note: "These are planning bands, not local price quotations.",
    },
    revenue_formula: { available: false, formula_description: "", missing_inputs: [], message: "" },
    break_even: { available: false, text: "" },
  },
  do_this_first: [],
  roadmap: [],
  checklist: { validate: [], people_to_contact: [], documents_permissions: [], tools_suppliers: [], marketing_launch: [] },
  risks: [],
  strategic_question: "Will enough people actually pay for this before you commit to a full build-out?",
  evidence_summary: { confirmed_facts: [], key_assumptions: [] },
};

describe("MoneyPlan", () => {
  it("shows a track-specific smallest-starting-plan when no budget was provided, not just a prompt to add capital", () => {
    renderMoneyPlan(BASE_PLAN);
    expect(screen.getByText(/starting small, medium, and more established/)).toBeInTheDocument();
    expect(screen.getByText("Lean test")).toBeInTheDocument();
    expect(screen.getByText("Small launch")).toBeInTheDocument();
    expect(screen.getByText("More established setup")).toBeInTheDocument();
    expect(screen.getByText("₹3,000–₹8,000")).toBeInTheDocument();
  });

  it("shows real percentage-based categories when a budget is provided", () => {
    const withBudget: BusinessPlan = {
      ...BASE_PLAN,
      money_plan: {
        ...BASE_PLAN.money_plan,
        available_capital: { amount: 50000, currency: "INR", context: "You told me you have 50,000 INR." },
        budget_allocation: {
          available: true,
          currency: "INR",
          total: 50000,
          categories: [{ name: "Setup / equipment", pct: 30, amount: 15000 }],
          note: "Planning allocation, not a researched local price.",
        },
      },
    };
    renderMoneyPlan(withBudget);
    expect(screen.getByText("Setup / equipment")).toBeInTheDocument();
    expect(screen.queryByText("Lean test")).not.toBeInTheDocument();
  });

  it("v2 plan with no documents explains what is missing and shows no starting bands or splits", () => {
    const v2: BusinessPlan = {
      ...BASE_PLAN,
      business_plan_version: "v2",
      money_plan: {
        ...BASE_PLAN.money_plan,
        budget_allocation: { available: false, reason: "No budget breakdown yet. Add your costs in the Finance workspace." },
      },
    };
    renderMoneyPlan(v2);
    expect(screen.getByText(/Add your costs in the Finance workspace/)).toBeInTheDocument();
    expect(screen.queryByText("Lean test")).not.toBeInTheDocument();
    expect(screen.queryByText(/planning bands/)).not.toBeInTheDocument();
  });

  it("v2 plan built from the person's own documents shows their lines and the document versions", () => {
    const v2: BusinessPlan = {
      ...BASE_PLAN,
      business_plan_version: "v2",
      money_plan: {
        ...BASE_PLAN.money_plan,
        budget_allocation: {
          available: true,
          currency: "INR",
          total: 100000,
          categories: [{ name: "Setup (one-time)", pct: 100, amount: 100000, why: "Your one-time costs (2 your figure).", buy_items: [] }],
          note: "Built from your Finance and Procurement documents, not from typical proportions.",
          based_on: { finance_version: 2, procurement_version: null },
        },
      },
    };
    renderMoneyPlan(v2);
    expect(screen.getByText("Setup (one-time)")).toBeInTheDocument();
    expect(screen.getByText(/not from typical proportions/)).toBeInTheDocument();
  });

  it("has no accessibility violations", async () => {
    const { container } = renderMoneyPlan(BASE_PLAN);
    expect(await axe(container)).toHaveNoViolations();
  });

  it("backward compatibility: renders without crashing when a category has no buy_items (an analysis saved before this feature existed)", () => {
    const legacyPlan: BusinessPlan = {
      ...BASE_PLAN,
      money_plan: {
        ...BASE_PLAN.money_plan,
        available_capital: { amount: 50000, currency: "INR", context: null },
        budget_allocation: {
          available: true,
          currency: "INR",
          total: 50000,
          // Simulates an old stored analysis JSON with the pre-itemization shape (no buy_items key).
          categories: [{ name: "Setup / equipment", pct: 30, amount: 15000, why: "n/a" } as never],
          note: "n/a",
        },
      },
    };
    expect(() => renderMoneyPlan(legacyPlan)).not.toThrow();
    expect(screen.getByText("Setup / equipment")).toBeInTheDocument();
  });

  it("Master Fix pass, Issue 2: shows concrete itemized purchase guidance, not just a category name", () => {
    const withItems: BusinessPlan = {
      ...BASE_PLAN,
      money_plan: {
        ...BASE_PLAN.money_plan,
        available_capital: { amount: 50000, currency: "INR", context: null },
        budget_allocation: {
          available: true,
          currency: "INR",
          total: 50000,
          categories: [
            {
              name: "Equipment upgrades",
              pct: 25,
              amount: 12500,
              why: "Home equipment is rarely built for more-than-household volume.",
              buy_items: [
                { item: "A 750–1000W mixer/grinder rated for repeated daily batches", why: "The actual bottleneck to fix first.", priority: "Essential" },
                { item: "A small cooler/fridge, only if ingredients need cold storage", why: "Only needed if ingredients spoil at room temperature.", priority: "Useful later" },
              ],
            },
          ],
          note: "Planning allocation, not a researched local price.",
        },
      },
    };
    renderMoneyPlan(withItems);
    expect(screen.getByText(/A 750–1000W mixer\/grinder/)).toBeInTheDocument();
    expect(screen.getByText("Essential")).toBeInTheDocument();
    expect(screen.getByText("Useful later")).toBeInTheDocument();
  });
});
