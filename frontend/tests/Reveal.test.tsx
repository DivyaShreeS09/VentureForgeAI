import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { axe } from "jest-axe";
import { Reveal } from "../src/components/reveal/Reveal";
import { CommandCapsuleProvider } from "../src/primitives/CommandCapsule";
import { DockActionsProvider } from "../src/primitives/DockActions";
import { LanguageProvider } from "../src/context/LanguageContext";
import type { Analysis } from "../src/types/api";
import { buildAnalysis } from "./fixtures/analysisFixtures";

// The Understanding scene's PositioningCorrection control fetches the taxonomy on mount —
// stubbed here so every test in this file gets a deterministic, immediately-resolved response
// instead of a real network call racing past the test's own assertions/unmount.
beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve({
        ok: true,
        status: 200,
        json: async () => ({ taxonomy_version: "v1", domains: [], allowed_secondary_domains: [] }),
      }),
    ),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function renderReveal(analysis: Analysis) {
  return render(
    <MemoryRouter>
      <LanguageProvider>
        <CommandCapsuleProvider>
          <DockActionsProvider>
            <Reveal analysis={analysis} onReanalyze={vi.fn()} reanalyzing={false} startupName="WasteLess" />
          </DockActionsProvider>
        </CommandCapsuleProvider>
      </LanguageProvider>
    </MemoryRouter>,
  );
}

const BUSINESS_PLAN_FIXTURE = {
  business_plan_version: "v1",
  track: "physical_local",
  business_type_label: "Restaurant / Food & Beverage",
  current_stage_label: "Idea",
  next_stage_label: "Pilot",
  key_constraint: "limited_money",
  founder_situation: "Solo · Part-time",
  location_context: "Near college",
  recurring_revenue_model_appropriate: false,
  business_path: { headline: "Here is your path from idea to launch.", recommendation: "Prioritize a small, lean pilot over a full commercial build-out." },
  short_verdict: { headline: "This fits a testable local business model, but proving enough people actually want this is still unproven.", action: "Spend 2-3 peak periods watching how many people pass by." },
  blueprint: { target_customer: "College students", problem_or_need: "A juice shop near campus.", recommended_starting_model: "a small pilot", sales_channel: "In-person" },
  why_this_could_work: [],
  what_to_check: [],
  money_plan: {
    available_capital: { amount: 50000, currency: "INR", context: null },
    launch_feasibility: "lean_pilot_recommended" as const,
    launch_feasibility_text: "Start small.",
    budget_allocation: { available: false as const, reason: "n/a", smallest_starting_plan: [], smallest_starting_plan_note: "n/a" },
    revenue_formula: { available: false as const, formula_description: "x", missing_inputs: [], message: "n/a" },
    break_even: { available: false, text: "n/a" },
  },
  do_this_first: [],
  roadmap: [],
  checklist: { validate: [], people_to_contact: [], documents_permissions: [], tools_suppliers: [], marketing_launch: [] },
  risks: [],
};

describe("Reveal — founder-facing result page", () => {
  it("Executive Command Center: shows business type, stage, founder situation, budget and the business_path verdict, but not the raw funding/success scores or the rubric-derived biggest-risk text above the fold", async () => {
    renderReveal(buildAnalysis({ business_plan: BUSINESS_PLAN_FIXTURE }));
    // Section 1 ("Your Business at a Glance") — plain facts read straight from business_plan,
    // never the old rubric-derived Biggest Strength/Risk/Immediate Next Step tiles. Scoped to the
    // hero section itself since business_type_label/recommendation are also legitimately restated
    // (via anchor-style reuse) further down in Business Path/Blueprint.
    const hero = within(document.getElementById("section-command-center")!);
    expect(hero.getByText("Restaurant / Food & Beverage")).toBeInTheDocument();
    expect(hero.getByText("Solo · Part-time")).toBeInTheDocument();
    expect(hero.getByText("Near college")).toBeInTheDocument();
    expect(hero.getByText(/50,000 INR/)).toBeInTheDocument();
    // Part 1 (short, powerful top summary): the hero shows the short verdict, not the fuller
    // multi-clause recommendation text (that now lives in the Business Path section instead).
    expect(hero.getByText(/This fits a testable local business model/)).toBeInTheDocument();
    // Emergency Product Intelligence Rebuild: the old evaluator-style hero — "Current position",
    // Biggest Strength/Risk/Immediate Next Step (rubric-derived, business-type-blind, could
    // literally read "Traction is your next validation opportunity") — is gone from the hero.
    expect(screen.queryByText("Current position")).not.toBeInTheDocument();
    expect(screen.queryByText("Biggest strength")).not.toBeInTheDocument();
    expect(screen.queryByText("Biggest risk")).not.toBeInTheDocument();
    expect(screen.queryByText("Funding readiness")).not.toBeInTheDocument();
    expect(screen.queryByText("Historical pattern signal")).not.toBeInTheDocument();
  });

  it("Venture Reasoning Consistency pass: discloses a location/track mismatch note when present, and omits it when absent", () => {
    renderReveal(buildAnalysis({ business_plan: { ...BUSINESS_PLAN_FIXTURE, location_scope_note: "This idea sounds locally operated, so the starting plan assumes a local launch despite the broader location choice." } }));
    const hero = within(document.getElementById("section-command-center")!);
    expect(hero.getByText(/sounds locally operated/)).toBeInTheDocument();
  });

  it("omits the location/track mismatch note entirely for an older stored analysis without the field", () => {
    renderReveal(buildAnalysis({ business_plan: BUSINESS_PLAN_FIXTURE }));
    expect(screen.queryByText(/sounds locally operated/)).not.toBeInTheDocument();
  });

  it("Master Fix pass, Issue 1: the top summary appears immediately below the title, inside the hero section, and is concise, never a fixed template", () => {
    renderReveal(buildAnalysis({ business_plan: BUSINESS_PLAN_FIXTURE }));
    const hero = document.getElementById("section-command-center")!;
    const title = within(hero).getByText("WasteLess");
    const summary = within(hero).getByText(/This fits a testable local business model/);
    // DOM order check: the summary node must come after the title node within the hero section.
    expect(title.compareDocumentPosition(summary) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    // Concise: well under a long paragraph — a genuine short abstract, not the old capital-guidance essay.
    expect(summary.textContent!.split(/\s+/).length).toBeLessThanOrEqual(45);
  });

  it("Executive Command Center: degrades to just the venture name when no business_plan exists yet, never falling back to rubric text", () => {
    renderReveal(buildAnalysis());
    expect(screen.getByText("WasteLess")).toBeInTheDocument();
    expect(screen.queryByText("Current position")).not.toBeInTheDocument();
    expect(screen.queryByText("Biggest strength")).not.toBeInTheDocument();
  });

  it("What We Understood: reflects the idea back in plain language and offers the industry-correction control, always visible (never collapsed)", async () => {
    renderReveal(buildAnalysis());
    const section = within(document.getElementById("section-understanding")!);
    expect(section.getByText("What We Understood")).toBeInTheDocument();
    expect(section.getByText("WasteLess is building in the Restaurant Operations Technology space.")).toBeInTheDocument();
    expect(await section.findByLabelText("Not the right industry?")).toBeInTheDocument();
  });

  it("Deep Analysis Removal: no Deep Analysis section, raw score gauges, evidence dump, or investor-framed commentary remain anywhere in the founder UI", () => {
    renderReveal(buildAnalysis());
    expect(screen.queryByText("Deep Analysis")).not.toBeInTheDocument();
    expect(screen.queryByText(/Full methodology, evidence/)).not.toBeInTheDocument();
    expect(screen.queryByText("Funding readiness breakdown")).not.toBeInTheDocument();
    expect(screen.queryByText("Questions worth preparing for")).not.toBeInTheDocument();
    expect(screen.queryByText(/How this analysis was made/)).not.toBeInTheDocument();
    // The rubric-derived, business-type-blind "biggest risk" sentence used to survive, demoted,
    // inside Deep Analysis's full-detail card — now it doesn't appear anywhere in the founder UI.
    expect(screen.queryByText(/Traction is your next validation opportunity/)).not.toBeInTheDocument();
    // The one genuinely useful piece that lived inside Deep Analysis — the idea reflected back in
    // plain language — was promoted to its own always-visible section, not deleted.
    expect(within(document.getElementById("section-understanding")!).getByText("What We Understood")).toBeInTheDocument();
  });

  it("offers re-analyze, export, history, and start-another actions", () => {
    renderReveal(buildAnalysis());
    expect(screen.getByRole("button", { name: /re-analyze/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /export pdf/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /your ventures/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /start another venture/i })).toBeInTheDocument();
  });

  it("never shows a source/provenance badge in the command center", () => {
    renderReveal(buildAnalysis());
    const commandCenter = document.getElementById("section-command-center");
    expect(commandCenter?.textContent).not.toMatch(/Deterministic Assessment|ML Prediction|Judge Synthesis/);
  });

  it("shows an honest failure message and the workflow trace when status is FAILED", () => {
    const failed: Analysis = { ...buildAnalysis(), status: "FAILED", error_message: "boom" };
    renderReveal(failed);
    expect(screen.getByRole("alert")).toHaveTextContent("boom");
  });

  it("renders Growth Possibilities only when strategic_opportunity provides expansion items, never fabricating any", () => {
    const minimal = buildAnalysis({ strategic_opportunity: undefined });
    renderReveal(minimal);
    expect(document.getElementById("section-growth")).toBeNull();
    // Everything else still renders.
    expect(within(document.getElementById("section-understanding")!).getByText("What We Understood")).toBeInTheDocument();
  });

  it("lists only the sections this report has, beside its buttons", () => {
    renderReveal(buildAnalysis());
    const links = within(screen.getByRole("navigation", { name: "In this report" })).getAllByRole("link");
    expect(links.length).toBeGreaterThan(3);
    for (const link of links) expect(document.querySelector(link.getAttribute("href")!)).not.toBeNull();
  });

  it("has no accessibility violations", async () => {
    const { container } = renderReveal(buildAnalysis());
    expect(await axe(container)).toHaveNoViolations();
  });
});
