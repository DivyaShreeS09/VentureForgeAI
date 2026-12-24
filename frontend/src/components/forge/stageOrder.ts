/** Founder-facing stage vocabulary for Act IV (The Forging) — must exactly match
 * backend/app/analysis/stage_labels.py's STAGE_ORDER by name (a shared vocabulary of plain-language
 * labels, not shared logic: the backend alone decides which real orchestrator node maps to which
 * label and writes the authoritative `current_stage` string onto the Analysis row; this file only
 * needs to know the fixed order those strings appear in, so it can render "done / current /
 * upcoming" from a single real field without knowing any raw node id). */
export const STAGE_ORDER: string[] = [
  "Reading Your Idea",
  "Understanding Your Industry",
  "Scoring Your Readiness",
  "Comparing Historical Patterns",
  "Modeling Your Revenue",
  "Studying Your Market",
  "Mapping Your Growth Strategy",
  "Checking Your Evidence",
  "Preparing Your Mentor Report",
];

export interface StageStatus {
  label: string;
  state: "done" | "current" | "upcoming";
}

/** The nine backend stages grouped into five plain steps. Each group is a contiguous run of
 * STAGE_ORDER, in the order the backend really runs them. */
export const FOUNDER_STEPS: { label: string; stages: string[] }[] = [
  { label: "Understanding your business", stages: ["Reading Your Idea", "Understanding Your Industry"] },
  { label: "Looking at your money plan", stages: ["Scoring Your Readiness", "Comparing Historical Patterns", "Modeling Your Revenue"] },
  { label: "Checking your market", stages: ["Studying Your Market"] },
  { label: "Finding your biggest challenge", stages: ["Mapping Your Growth Strategy", "Checking Your Evidence"] },
  { label: "Preparing your results", stages: ["Preparing Your Mentor Report"] },
];

export interface FounderStepStatus {
  label: string;
  state: "done" | "current" | "upcoming";
}

/** Same derivation rules as `deriveStageStatuses`, just resolved against the 5 grouped founder
 * steps instead of the raw 9 backend stages — a group is "current" if the real current stage
 * falls anywhere inside it, "done" once the real current stage has moved past every stage in it
 * (or the run is terminal), and "upcoming" otherwise. */
export function deriveFounderSteps(currentStage: string | null, isTerminal: boolean): FounderStepStatus[] {
  const currentIndex = currentStage ? STAGE_ORDER.indexOf(currentStage) : -1;
  return FOUNDER_STEPS.map((step) => {
    const stageIndexes = step.stages.map((s) => STAGE_ORDER.indexOf(s));
    const lastIndexInStep = Math.max(...stageIndexes);
    const firstIndexInStep = Math.min(...stageIndexes);
    if (isTerminal && currentIndex >= firstIndexInStep) return { label: step.label, state: "done" as const };
    if (currentIndex > lastIndexInStep) return { label: step.label, state: "done" as const };
    if (currentIndex >= firstIndexInStep && currentIndex <= lastIndexInStep) {
      return { label: step.label, state: "current" as const };
    }
    return { label: step.label, state: "upcoming" as const };
  });
}

/** Derives each stage's real status from the two real signals available: `currentStage` (the
 * backend's own last-completed-node label) and whether the run has already reached a terminal
 * status. Never infers anything about a stage the backend hasn't actually reported reaching. */
export function deriveStageStatuses(currentStage: string | null, isTerminal: boolean): StageStatus[] {
  const currentIndex = currentStage ? STAGE_ORDER.indexOf(currentStage) : -1;
  return STAGE_ORDER.map((label, index) => {
    if (isTerminal && index <= currentIndex) return { label, state: "done" as const };
    if (index < currentIndex) return { label, state: "done" as const };
    if (index === currentIndex) return { label, state: "current" as const };
    return { label, state: "upcoming" as const };
  });
}
