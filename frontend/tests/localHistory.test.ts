import { beforeEach, describe, expect, it } from "vitest";
import { clearHistory, deleteHistoryEntry, listHistory, recordAnalysis } from "../src/services/localHistory";
import type { Analysis } from "../src/types/api";

function makeAnalysis(overrides: Partial<Analysis> = {}): Analysis {
  return {
    id: "analysis-1",
    startup_id: "startup-1",
    status: "COMPLETED",
    industry_model_version: "v2",
    industry_prediction: {
      predicted_industry: "HealthTech",
      confidence: 0.53,
      alternatives: [],
      model_version: "v2",
      explanation: { method: "linear", available: true, terms: [] },
    },
    funding_rubric_version: "v1",
    // A genuine idea-stage venture's rubric score is legitimately near 0 — the exact case that
    // used to leak into History as a misleading "0/100" before this fix (see localHistory.ts).
    funding_assessment: {
      rubric_version: "v1",
      overall_score: 0,
      level: "early_stage",
      breakdown: [],
      missing_evidence: [],
      disclaimer: "",
    },
    judge_summary: {
      overall_assessment: "",
      strengths: [],
      weaknesses: [],
      missing_evidence: [],
      next_actions: [],
      confidence_level: "low",
      source_attribution: {},
    },
    founder_dashboard: {
      founder_dashboard_version: "v1",
      label: "Business Assessment",
      label_note: "",
      opportunity_score: 60,
      budget_fit_score: 40,
      launch_readiness_score: 30,
      growth_potential_score: 70,
      funding_potential_score: 50,
      funding_potential_note: "",
      funding_route: "",
      funding_improvements: [],
      verdict: "Worth testing on a small scale.",
      strengths: [],
      risks: [],
    },
    business_plan: undefined,
    workflow_trace: [],
    error_message: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}

describe("localHistory", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("records a completed analysis using the real founder-facing score, not the deprecated rubric", () => {
    // funding_assessment.overall_score is 0 here (a real, legitimate idea-stage rubric result),
    // but founder_dashboard's four scores (60/40/30/70, averaging 50) are what the founder
    // actually saw on their result page — History must show that, never a stale/superseded 0.
    recordAnalysis("Nova", makeAnalysis());
    const entries = listHistory();

    expect(entries).toHaveLength(1);
    expect(entries[0]).toMatchObject({
      analysisId: "analysis-1",
      name: "Nova",
      industry: "HealthTech",
      score: 50,
      verdict: "Worth testing on a small scale.",
    });
  });

  it("falls back to the old rubric score only for a pre-founder_dashboard analysis", () => {
    const analysis = makeAnalysis({ founder_dashboard: null, funding_assessment: { ...makeAnalysis().funding_assessment!, overall_score: 32 } });
    recordAnalysis("Nova", analysis);
    expect(listHistory()[0].score).toBe(32);
  });

  it("replaces an existing entry for the same analysis id instead of duplicating it", () => {
    recordAnalysis("Nova", makeAnalysis());
    recordAnalysis("Nova", makeAnalysis({ founder_dashboard: { ...makeAnalysis().founder_dashboard!, opportunity_score: 90 } }));

    const entries = listHistory();
    expect(entries).toHaveLength(1);
    expect(entries[0].score).not.toBe(50);
  });

  it("deletes a single entry by analysis id", () => {
    recordAnalysis("Nova", makeAnalysis());
    recordAnalysis("Atlas", makeAnalysis({ id: "analysis-2", startup_id: "startup-2" }));

    deleteHistoryEntry("analysis-1");
    const entries = listHistory();

    expect(entries).toHaveLength(1);
    expect(entries[0].name).toBe("Atlas");
  });

  it("clears all history", () => {
    recordAnalysis("Nova", makeAnalysis());
    clearHistory();
    expect(listHistory()).toHaveLength(0);
  });
});
