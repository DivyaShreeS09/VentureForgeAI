import type { MentorInterpretation } from "../types/api";

export type FounderDecisionLabel = "Ready to Move Forward" | "Getting Close" | "Worth Validating" | "Resolve This First";

export interface FounderDecision {
  label: FounderDecisionLabel;
  reason: string;
  detail: string[];
}

/** Derives one of four founder-facing labels from data the backend has already computed
 * (mentor_verdict.readiness_level + founder_guidance_items) — a presentation-only synthesis, never
 * a new prediction or score. The underlying readiness_level/guidance items and the 4-branch logic
 * are the backend's. The labels avoid an investor's up-or-down call ("Should Build", "High Risk"),
 * which is the wrong question at the idea stage. Every label is still paired with the exact reasoning, never shown bare. */
export function deriveFounderDecision(mentor: MentorInterpretation): FounderDecision {
  const { readiness_level, concise_verdict, strongest_signal, biggest_risk, immediate_priority } = mentor.mentor_verdict;
  const confirmedRisks = mentor.founder_guidance_items.filter((i) => i.category === "confirmed_risk");

  const detail = [strongest_signal, biggest_risk, immediate_priority];

  if (confirmedRisks.length > 0) {
    return {
      label: "Resolve This First",
      reason: `${confirmedRisks[0].title} ${confirmedRisks[0].why_it_matters}`,
      detail,
    };
  }
  if (readiness_level === "ready") {
    return { label: "Ready to Move Forward", reason: concise_verdict, detail };
  }
  if (readiness_level === "developing") {
    return { label: "Getting Close", reason: `${concise_verdict} ${immediate_priority}`, detail };
  }
  return { label: "Worth Validating", reason: `${concise_verdict} ${immediate_priority}`, detail };
}
