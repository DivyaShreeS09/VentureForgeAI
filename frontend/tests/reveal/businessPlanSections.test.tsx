import { fireEvent, render as rtlRender, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { LanguageProvider } from "../../src/context/LanguageContext";
import type { BusinessPlan } from "../../src/types/api";

// Every component under test here reads `useLanguage()` (live translation of founder-facing
// content, Final Integration pass) and `BusinessBlueprint` additionally renders a `<Link>` (the
// Location Intelligence nav link) — both need real providers in the tree, so `render` is
// redefined once here rather than touching every call site below.
function render(ui: ReactElement) {
  return rtlRender(
    <MemoryRouter>
      <LanguageProvider>{ui}</LanguageProvider>
    </MemoryRouter>,
  );
}
import { BusinessPath } from "../../src/components/reveal/BusinessPath";
import { BusinessBlueprint } from "../../src/components/reveal/BusinessBlueprint";
import { WhyAndWhatToCheck } from "../../src/components/reveal/WhyAndWhatToCheck";
import { MoneyPlan } from "../../src/components/reveal/MoneyPlan";
import { WhatToDoNext } from "../../src/components/reveal/WhatToDoNext";
import { Checklist } from "../../src/components/reveal/Checklist";
import { RisksSection } from "../../src/components/reveal/RisksSection";
import { WhatYouNeed } from "../../src/components/reveal/WhatYouNeed";
import { FounderDashboard } from "../../src/components/reveal/FounderDashboard";
import { GrowthPossibilities } from "../../src/components/reveal/GrowthPossibilities";
import type { FounderDashboard as FounderDashboardData, StrategicOpportunityItem } from "../../src/types/api";

function buildPlan(overrides: Partial<BusinessPlan> = {}): BusinessPlan {
  return {
    business_plan_version: "v1",
    track: "physical_local",
    business_type_label: "Restaurant / Food & Beverage",
    current_stage_label: "Pilot Operation",
    next_stage_label: "Early Revenue",
    key_constraint: "limited_money",
    business_path: {
      headline: "Here is your path from idea to launch.",
      recommendation: "Prioritize a small, lean pilot over a full commercial build-out.",
    },
    blueprint: {
      target_customer: "College students near campus",
      problem_or_need: "Affordable meals near college",
      recommended_starting_model: "a small, limited-scope pilot",
      sales_channel: "In-person, at your chosen location",
    },
    why_this_could_work: [
      { advantage: "A location with steady passing traffic can provide a built-in pool of potential customers.", status: "Potential — needs testing" },
    ],
    what_to_check: ["Customer flow — check how many people pass your intended location."],
    what_you_need: {
      to_buy: ["Blender/juicer", "Storage containers"],
      to_learn: ["Basic food preparation and hygiene"],
      to_arrange: ["A location — stall, cart, or shared space"],
      people_services: ["A local supplier for ingredients"],
      compliance_note: "Check local food-safety and municipal requirements before operating.",
    },
    do_this_first: [
      { action: "Spend 2-3 peak periods observing footfall at your intended location.", why: "Confirms there's enough passing customer flow before you spend anything.", done: "You have a simple estimate of daily passing customers." },
    ],
    money_plan: {
      available_capital: { amount: 30000, currency: "INR", context: "You told me you have 30,000 INR available to start with." },
      launch_feasibility: "lean_pilot_recommended",
      launch_feasibility_text: "This product doesn't have real data on rent, equipment, or licensing costs.",
      budget_allocation: {
        available: true,
        currency: "INR",
        total: 30000,
        categories: [
          { name: "Setup / equipment", pct: 30, amount: 9000 },
          { name: "Ingredients / initial stock", pct: 25, amount: 7500 },
        ],
        note: "These are planning allocations, not researched local prices.",
      },
      revenue_formula: {
        available: false,
        formula_description: "monthly revenue = average order value x customers per day x operating days per month",
        missing_inputs: ["operating days per week"],
        message: "Add operating days per week to unlock your revenue scenario.",
      },
      break_even: { available: false, text: "Add your fixed monthly costs and variable cost per unit." },
    },
    roadmap: [
      { period: "Days 1-7", goal: "Confirm demand", actions: ["Talk to 10 students"], expected_outcome: "You know whether the problem is real." },
      { period: "Days 8-14", goal: "Line up a pilot", actions: ["Recruit one pilot site"], expected_outcome: "You have a real pilot commitment." },
    ],
    checklist: {
      validate: ["Confirm real people will pay your target price."],
      people_to_contact: ["Anyone who has run a similar business locally."],
      documents_permissions: ["Check local food registration and municipal requirements."],
      tools_suppliers: ["Identify 2-3 possible suppliers."],
      marketing_launch: ["Tell your immediate network."],
    },
    risks: [
      { risk: "You haven't confirmed this problem is real yet", why_it_matters: "Interviews do not describe a repeated costly problem.", what_you_can_do_now: "Interview target users before committing scope." },
    ],
    ...overrides,
  };
}

describe("BusinessPath", () => {
  it("shows business type, stage, and constraint", () => {
    render(<BusinessPath plan={buildPlan()} />);
    expect(screen.getByText("Here is your path from idea to launch.")).toBeInTheDocument();
    expect(screen.getByText("Restaurant / Food & Beverage")).toBeInTheDocument();
    expect(screen.getByText("Pilot Operation")).toBeInTheDocument();
  });

  it("shows the fuller recommendation text — the hero now shows only a short verdict instead", () => {
    // Part 1 (short, powerful top summary): the hero (ExecutiveCommandCenter) now shows a short
    // `short_verdict` sentence instead of this fuller text, so this section is where it lives.
    render(<BusinessPath plan={buildPlan()} />);
    expect(screen.getByText(/Prioritize a small, lean pilot/)).toBeInTheDocument();
  });
});

describe("BusinessBlueprint", () => {
  it("renders target customer, problem, starting model, and sales channel", () => {
    render(<BusinessBlueprint plan={buildPlan()} />);
    expect(screen.getByText("College students near campus")).toBeInTheDocument();
    expect(screen.getByText("a small, limited-scope pilot")).toBeInTheDocument();
  });
});

describe("WhyAndWhatToCheck", () => {
  it("labels potential advantages as unproven and lists what to check", () => {
    render(<WhyAndWhatToCheck plan={buildPlan()} />);
    expect(screen.getByText(/A location with steady passing traffic/)).toBeInTheDocument();
    expect(screen.getByText("Potential — needs testing")).toBeInTheDocument();
    expect(screen.getByText("Customer flow")).toBeInTheDocument();
  });

  it("renders nothing when both lists are empty", () => {
    const { container } = render(<WhyAndWhatToCheck plan={buildPlan({ why_this_could_work: [], what_to_check: [] })} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("WhatToDoNext", () => {
  it("shows the first action, why it matters, and what success looks like", () => {
    render(<WhatToDoNext plan={buildPlan()} />);
    expect(screen.getByText(/Spend 2-3 peak periods observing footfall/)).toBeInTheDocument();
    expect(screen.getByText(/Confirms there's enough passing customer flow/)).toBeInTheDocument();
    expect(screen.getByText(/You have a simple estimate of daily passing customers/)).toBeInTheDocument();
  });

  it("also shows the sequenced roadmap in the same section", () => {
    render(<WhatToDoNext plan={buildPlan()} />);
    expect(screen.getByText("Days 1-7")).toBeInTheDocument();
    expect(screen.getByText("Confirm demand")).toBeInTheDocument();
    expect(screen.getByText("You know whether the problem is real.")).toBeInTheDocument();
  });

  it("renders nothing when there are no first actions and no roadmap", () => {
    const { container } = render(<WhatToDoNext plan={buildPlan({ do_this_first: [], roadmap: [] })} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("still renders the roadmap half even when there are no first actions", () => {
    render(<WhatToDoNext plan={buildPlan({ do_this_first: [] })} />);
    expect(screen.getByText("Confirm demand")).toBeInTheDocument();
  });
});

describe("MoneyPlan", () => {
  it("shows available capital and feasibility without claiming the budget is definitely sufficient", () => {
    render(<MoneyPlan plan={buildPlan()} />);
    expect(screen.getByText(/30,000 INR/)).toBeInTheDocument();
    expect(screen.getByText("Likely better suited to a lean pilot")).toBeInTheDocument();
  });

  it("shows the missing-inputs message instead of a fabricated revenue number", () => {
    render(<MoneyPlan plan={buildPlan()} />);
    expect(screen.getByText(/Add operating days per week to unlock/)).toBeInTheDocument();
    expect(screen.queryByText("conservative")).not.toBeInTheDocument();
  });

  it("renders real revenue scenarios when the formula is available", () => {
    const plan = buildPlan({
      money_plan: {
        ...buildPlan().money_plan,
        revenue_formula: {
          available: true,
          formula_description: "monthly revenue = clients x average price per client",
          inputs: { price_per_client: 500, client_count: 4 },
          monthly_scenarios: { conservative: 1600, expected: 2000, strong: 2400 },
        },
      },
    });
    render(<MoneyPlan plan={plan} />);
    expect(screen.getByText(/2,000/)).toBeInTheDocument();
  });

  it("labels the budget allocation as a planning scenario, not a researched price", () => {
    render(<MoneyPlan plan={buildPlan()} />);
    expect(screen.getByText(/not researched local prices/)).toBeInTheDocument();
  });
});

describe("Checklist", () => {
  it("renders every checklist category with non-jurisdiction-specific phrasing", () => {
    render(<Checklist plan={buildPlan()} />);
    expect(screen.getByText("Things to validate")).toBeInTheDocument();
    expect(screen.getByText(/Check local food registration and municipal requirements/)).toBeInTheDocument();
  });
});

describe("Checklist when the plan carries none (business_plan_version v2)", () => {
  it("renders nothing rather than empty cards", () => {
    const base = buildPlan();
    const empty = { ...base, checklist: { validate: [], people_to_contact: [], documents_permissions: [], tools_suppliers: [], marketing_launch: [] } };
    const { container } = render(<Checklist plan={empty} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("RisksSection", () => {
  it("renders each risk with Risk / Why it matters / What you can do now", () => {
    render(<RisksSection plan={buildPlan()} />);
    expect(screen.getByText("You haven't confirmed this problem is real yet")).toBeInTheDocument();
    expect(screen.getByText("Why it matters")).toBeInTheDocument();
    expect(screen.getByText("What you can do now")).toBeInTheDocument();
  });

  it("renders nothing when there are no risks", () => {
    const { container } = render(<RisksSection plan={buildPlan({ risks: [] })} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows only the top 3 risks up front for a long risk list, revealing the rest via Show more", () => {
    const risks = Array.from({ length: 6 }, (_, i) => ({
      risk: `Risk ${i + 1}`,
      why_it_matters: `Why ${i + 1} matters`,
      what_you_can_do_now: `Do ${i + 1} now`,
    }));
    render(<RisksSection plan={buildPlan({ risks })} />);
    expect(screen.getByText("Risk 1")).toBeInTheDocument();
    expect(screen.getByText("Risk 3")).toBeInTheDocument();
    expect(screen.queryByText("Risk 4")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /show 3 more risks/i }));
    expect(screen.getByText("Risk 4")).toBeInTheDocument();
    expect(screen.getByText("Risk 6")).toBeInTheDocument();
  });
});

describe("WhatYouNeed", () => {
  it("renders buy/learn/arrange/people lists and the compliance note", () => {
    render(<WhatYouNeed plan={buildPlan()} />);
    expect(screen.getByText("Blender/juicer")).toBeInTheDocument();
    expect(screen.getByText("Basic food preparation and hygiene")).toBeInTheDocument();
    expect(screen.getByText(/Check local food-safety and municipal requirements/)).toBeInTheDocument();
  });

  it("shows build-path options only when the plan supplies them (digital track)", () => {
    const { rerender } = render(<WhatYouNeed plan={buildPlan()} />);
    expect(screen.queryByText("If you don't have this skill yet")).not.toBeInTheDocument();
    rerender(
      <MemoryRouter>
        <LanguageProvider>
          <WhatYouNeed
            plan={buildPlan({
              what_you_need: {
                to_buy: [], to_learn: [], to_arrange: [], people_services: [],
                compliance_note: "Check data-privacy obligations.",
                build_path_options: ["Option A — learn to build it yourself"],
              },
            })}
          />
        </LanguageProvider>
      </MemoryRouter>,
    );
    expect(screen.getByText("If you don't have this skill yet")).toBeInTheDocument();
  });
});

function buildDashboard(overrides: Partial<FounderDashboardData> = {}): FounderDashboardData {
  return {
    founder_dashboard_version: "v1",
    label: "Business Assessment",
    label_note: "Calculated from your business details — not a guaranteed prediction.",
    opportunity_score: 71,
    budget_fit_score: 62,
    launch_readiness_score: 34,
    growth_potential_score: 65,
    funding_potential_score: 55,
    funding_potential_note: "Reflects how fundable this could become as evidence builds.",
    funding_route: "Bootstrapping, personal savings, or a small local/business loan.",
    funding_improvements: ["Prove daily footfall and repeat visits with a real trial run"],
    verdict: "This idea looks practical to test at a small scale.",
    strengths: ["College-area footfall may create repeat demand"],
    risks: ["Footfall uncertainty"],
    score_details: {
      opportunity_score: { factors: [{ name: "Business type", value: "Resolved" }], why: "Opportunity is higher because your business type, location, and target customer are all specified.", improve: "Keep validating with real customers." },
      budget_fit_score: { factors: [{ name: "Stated budget", value: "50,000" }], why: "Budget Fit is moderate because your stated budget fits a lean pilot.", improve: "Plan for the smallest version that fits your budget." },
      launch_readiness_score: { factors: [{ name: "Current stage", value: "Idea" }], why: "Launch Readiness reflects being at the idea stage.", improve: "Close your top open risk to move this up." },
      growth_potential_score: { factors: [{ name: "Current stage", value: "Idea" }], why: "Growth Potential reflects real upside once demand is proven.", improve: "Prove repeat demand with your first real customers." },
    },
    ...overrides,
  };
}

describe("FounderDashboard", () => {
  it("shows all four scores, the verdict, and never claims to be a trained ML prediction", () => {
    render(<FounderDashboard dashboard={buildDashboard()} />);
    expect(screen.getByText("71")).toBeInTheDocument();
    expect(screen.getByText("62")).toBeInTheDocument();
    expect(screen.getByText("34")).toBeInTheDocument();
    expect(screen.getByText("65")).toBeInTheDocument();
    expect(screen.getByText(/practical to test at a small scale/)).toBeInTheDocument();
    expect(screen.getByText(/not a guaranteed prediction/)).toBeInTheDocument();
  });

  it("does not repeat the strengths list also shown in full by WhyAndWhatToCheck", () => {
    // Founder Output Audit + Experience Reorganization: `dashboard.strengths` is the same top-3
    // `why_this_could_work[].advantage` sentences WhyAndWhatToCheck renders in full a few sections
    // later — confirmed byte-identical by tracing both components' data source. The Verdict card
    // must show only its own sentence, not a second, bare copy of those same strengths.
    render(<FounderDashboard dashboard={buildDashboard()} />);
    expect(screen.queryByText("College-area footfall may create repeat demand")).not.toBeInTheDocument();
  });

  it("shows Funding Potential as a distinct score from the four dashboard rings", () => {
    render(<FounderDashboard dashboard={buildDashboard()} />);
    // The "55" and "/100" are separate elements (the number is the visual focal point, "/100" is
    // deliberately quieter) — match on combined textContent rather than a single text node.
    expect(screen.getByText((_content, el) => el?.textContent === "55/100")).toBeInTheDocument();
    expect(screen.getByText("Prove daily footfall and repeat visits with a real trial run")).toBeInTheDocument();
  });

  it("backward compatibility: renders without crashing when score_details is missing (an analysis saved before this feature existed)", () => {
    const legacyDashboard = { ...buildDashboard() };
    delete legacyDashboard.score_details;
    expect(() => render(<FounderDashboard dashboard={legacyDashboard as unknown as FounderDashboardData} />)).not.toThrow();
    // No info button should render for a score with no detail to show — never a broken/empty popover.
    expect(screen.queryAllByRole("button", { name: /how was this score assessed/i })).toHaveLength(0);
  });

  it("Master Fix pass, Issue 4: all four founder scores have a visible info control, and its content only appears after clicking", () => {
    render(<FounderDashboard dashboard={buildDashboard()} />);
    const infoButtons = screen.getAllByRole("button", { name: /how was this score assessed/i });
    expect(infoButtons).toHaveLength(4);

    expect(screen.queryByText(/Opportunity is higher because/)).not.toBeInTheDocument();
    fireEvent.click(infoButtons[0]);
    expect(screen.getByText(/Opportunity is higher because/)).toBeInTheDocument();
    expect(screen.getByText("Business type")).toBeInTheDocument();
    expect(screen.getByText("Keep validating with real customers.")).toBeInTheDocument();
  });

  it("each score's info content is venture-specific, not the same sentence for every score", () => {
    render(<FounderDashboard dashboard={buildDashboard()} />);
    for (const button of screen.getAllByRole("button", { name: /how was this score assessed/i })) {
      fireEvent.click(button);
    }
    expect(screen.getByText(/Opportunity is higher because/)).toBeInTheDocument();
    expect(screen.getByText(/Budget Fit is moderate because/)).toBeInTheDocument();
    expect(screen.getByText(/Launch Readiness reflects being at the idea stage/)).toBeInTheDocument();
    expect(screen.getByText(/Growth Potential reflects real upside/)).toBeInTheDocument();
  });
});

function buildGrowthItem(overrides: Partial<StrategicOpportunityItem> = {}): StrategicOpportunityItem {
  return {
    opportunity: "Additional Locations",
    reason: "Once one location proves it can run profitably, opening a second is the most direct way to grow.",
    evidence: "",
    confidence_tier: "reasonable_hypothesis",
    recommended_next_step: "",
    potential_revenue: "",
    difficulty: "",
    time_to_market: "",
    validation_effort: "",
    suitable_stage: "growth",
    ...overrides,
  };
}

describe("GrowthPossibilities", () => {
  it("renders each growth item's opportunity and reason", () => {
    render(<GrowthPossibilities items={[buildGrowthItem()]} />);
    expect(screen.getByText("Additional Locations")).toBeInTheDocument();
    expect(screen.getByText(/opening a second is the most direct way to grow/)).toBeInTheDocument();
  });

  it("renders nothing when there are no items", () => {
    const { container } = render(<GrowthPossibilities items={[]} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows only the top 3 growth directions up front, revealing the rest via Show more", () => {
    const items = Array.from({ length: 5 }, (_, i) => buildGrowthItem({ opportunity: `Growth ${i + 1}` }));
    render(<GrowthPossibilities items={items} />);
    expect(screen.getByText("Growth 1")).toBeInTheDocument();
    expect(screen.getByText("Growth 3")).toBeInTheDocument();
    expect(screen.queryByText("Growth 4")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /show 2 more growth directions/i }));
    expect(screen.getByText("Growth 4")).toBeInTheDocument();
    expect(screen.getByText("Growth 5")).toBeInTheDocument();
  });
});
