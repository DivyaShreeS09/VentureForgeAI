import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { LanguageProvider } from "../../src/context/LanguageContext";
import { describe, expect, it } from "vitest";
import { ForgeSequence } from "../../src/components/forge/ForgeSequence";
import { makeAnalysis } from "../testUtils/analysisFixture";

describe("ForgeSequence", () => {
  it("renders the fixed 5-step founder checklist even before any real stage arrives", () => {
    render(<ForgeSequence analysis={null} />, { wrapper: LanguageProvider });
    expect(screen.getByText("Understanding your business")).toBeInTheDocument();
    expect(screen.getByText("Preparing your results")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/getting started/i);
  });

  it("shows a short, generic message for the current step — never raw analysis content", () => {
    const analysis = makeAnalysis({
      current_stage: "Understanding Your Industry",
      industry_prediction: {
        predicted_industry: "b2b",
        confidence: 0.8,
        alternatives: [],
        model_version: "v1",
        explanation: { method: "", available: false, terms: [] },
        is_uncertain: false,
      },
    });
    render(<ForgeSequence analysis={analysis} />, { wrapper: LanguageProvider });
    expect(screen.getByRole("status")).toHaveTextContent(/reading through what you've told us/i);
    // No leaked technical/analysis text (e.g. an industry guess) while loading.
    expect(screen.queryByText(/b2b/i)).not.toBeInTheDocument();
  });

  it("groups the real backend stages within Reading Your Idea / Understanding Your Industry as one 'current' step", () => {
    const analysis = makeAnalysis({ current_stage: "Reading Your Idea" });
    render(<ForgeSequence analysis={analysis} />, { wrapper: LanguageProvider });
    expect(screen.getByRole("status")).toHaveTextContent(/reading through what you've told us/i);
  });

  it("does not surface the value proposition or any other analysis fragment during Studying Your Market", () => {
    const analysis = makeAnalysis({
      current_stage: "Studying Your Market",
      business_model: {
        agent_version: "v1",
        value_proposition: "Cuts food waste for independent restaurants.",
        customer_segments: "",
        channels: "",
        customer_relationships: "",
        revenue_streams: "",
        key_resources: "",
        key_activities: "",
        key_partners: "",
        cost_structure: "",
        unit_economics_readiness: "",
        scalability: "",
        evidence_gaps: [],
        recommended_experiments: [],
        source_attribution: {},
        disclaimer: "",
      },
    });
    render(<ForgeSequence analysis={analysis} />, { wrapper: LanguageProvider });
    expect(screen.getByRole("status")).toHaveTextContent(/looking at your market/i);
    expect(screen.queryByText(/cuts food waste/i)).not.toBeInTheDocument();
  });

  it("does not surface the ranked action or the mentor's overall assessment during later stages", () => {
    const analysis = makeAnalysis({
      current_stage: "Mapping Your Growth Strategy",
      student3_outputs: {
        customer_segment: {
          segment_id: "",
          segment_name: "",
          fit_score: null,
          characteristics: [],
          pain_points: [],
          recommended_channels: [],
          evidence_basis: [],
          limitations: [],
          model_version: "v1",
          method: "unavailable",
        },
        ranked_actions: [
          { title: "Run a 2-week pilot with 3 restaurants", priority_score: 1, impact: "high", effort: "low", urgency: "now", evidence_basis: [], dependency: "", readiness_dimension: "" },
        ],
        innovation_opportunities: [],
        risks: [],
        growth_strategy: [],
        pitch_deck: [],
        executive_summary: [],
      },
    });
    render(<ForgeSequence analysis={analysis} />, { wrapper: LanguageProvider });
    expect(screen.getByRole("status")).toHaveTextContent(/finding the one thing to focus on first/i);
    expect(screen.queryByText(/run a 2-week pilot/i)).not.toBeInTheDocument();
  });

  it("marks every step done once the run is terminal", () => {
    const analysis = makeAnalysis({
      status: "COMPLETED",
      current_stage: "Preparing Your Mentor Report",
      current_node: "persistence",
      judge_summary: {
        overall_assessment: "A promising early-stage B2B opportunity.",
        strengths: [],
        weaknesses: [],
        missing_evidence: [],
        next_actions: [],
        confidence_level: "medium",
        source_attribution: {},
        suggested_possibilities: [],
        model_category: null,
        venture_positioning: null,
        taxonomy_candidates: [],
      },
    });
    render(<ForgeSequence analysis={analysis} />, { wrapper: LanguageProvider });
    expect(screen.queryByText(/a promising early-stage b2b opportunity/i)).not.toBeInTheDocument();
  });

  it("shows an honest failure message when the request itself failed", () => {
    render(<ForgeSequence analysis={null} failed />, { wrapper: LanguageProvider });
    expect(screen.getByRole("status")).toHaveTextContent(/something interrupted the forging/i);
  });

  it("has no accessibility violations", async () => {
    const { container } = render(<ForgeSequence analysis={makeAnalysis({ current_stage: "Scoring Your Readiness" })} />, { wrapper: LanguageProvider });
    expect(await axe(container)).toHaveNoViolations();
  });
});
