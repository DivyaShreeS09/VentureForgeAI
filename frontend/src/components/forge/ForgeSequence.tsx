import { useLanguage } from "../../context/LanguageContext";
import { AnimatePresence, motion } from "framer-motion";
import { useMotionTier } from "../../motion/transitions";
import { GlassCard } from "../../primitives";
import { ForgeCore } from "./ForgeCore";
import { deriveFounderSteps, FOUNDER_STEPS } from "./stageOrder";
import type { Analysis } from "../../types/api";

interface Props {
  /** The real, incrementally-updated Analysis row (see useAnalysisProgress) — null only before
   * the very first real event/poll has arrived. */
  analysis: Analysis | null;
  /** An outright connection/request failure (never reached the backend at all) — distinct from
   * `analysis.status === "FAILED"`, which is a real orchestrator failure. */
  failed?: boolean;
}

/** One calm, generic sentence per founder-facing step — never a fragment of the analysis itself
 * (an industry guess, a revenue scenario note), which reads as stale content while still loading. */
const STEP_MESSAGE: Record<string, string> = {
  "Understanding your business": "Reading through what you've told us.",
  "Checking your market": "Looking at your market and who else is in it.",
  "Looking at your money plan": "Working out a realistic money plan.",
  "Finding your biggest challenge": "Finding the one thing to focus on first.",
  "Preparing your results": "Putting your results together.",
};

/** Act IV — "The Forging". Renders the real backend workflow (current_stage/status from
 * useAnalysisProgress) as a short, 5-step founder-facing progress screen — never a fabricated
 * percentage-of-completion narrative, never a step marked done before the backend itself reports
 * reaching it, never raw analysis content surfaced before the reveal. */
export function ForgeSequence({ analysis, failed = false }: Props) {
  const { t } = useLanguage();
  const sceneTransition = useMotionTier("scene");
  const isTerminal = analysis?.status === "COMPLETED" || analysis?.status === "FAILED";
  const coreState = failed || analysis?.status === "FAILED" ? "error" : analysis?.status === "COMPLETED" ? "done" : "running";
  const steps = deriveFounderSteps(analysis?.current_stage ?? null, !!isTerminal);
  const doneCount = steps.filter((s) => s.state === "done").length;
  const progress = isTerminal ? 1 : doneCount / FOUNDER_STEPS.length;

  const currentStep = steps.find((s) => s.state === "current");
  const displayText = failed
    ? "Something interrupted the forging — you can retry below."
    : (currentStep && STEP_MESSAGE[currentStep.label]) || "Getting started…";

  return (
    <div className="grid grid-cols-1 items-center gap-10 lg:grid-cols-[auto_1fr] lg:gap-16">
      <div className="flex justify-center">
        <ForgeCore state={coreState} progress={progress} />
      </div>

      {/* The one glass panel on this screen — Analysis is this product's "living AI command
          center" hero moment (Hero Moment Requirement), so a single floating panel over the
          ambient starfield is deliberate here, not a default applied everywhere. */}
      <GlassCard glow="accent-2" className="p-6 forge-sm:p-8">
        {/* Tailwind's preflight sets `list-style: none` globally, which in Chrome/Safari also
            silently strips the implicit ARIA list/listitem roles unless restored explicitly —
            confirmed missing in a real browser (jest-axe's static analysis doesn't catch this).
            The roles below are not actually redundant despite the lint rule's assumption. */}
        {/* eslint-disable-next-line jsx-a11y/no-redundant-roles */}
        <ol aria-label={t("Forging progress")} role="list" className="space-y-4">
          {steps.map((step) => (
            // eslint-disable-next-line jsx-a11y/no-redundant-roles
            <li key={step.label} role="listitem" className="flex items-center gap-3">
              <span
                aria-hidden="true"
                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[10px] font-semibold transition-colors ${
                  step.state === "done"
                    ? "bg-forge-confirmed text-forge-canvas"
                    : step.state === "current"
                      ? "bg-forge-accent text-forge-canvas animate-pulse"
                      : "bg-forge-text/[.12] text-forge-text-tertiary"
                }`}
              >
                {step.state === "done" ? "✓" : ""}
              </span>
              <span
                className={`text-forge-3 transition-colors ${
                  step.state === "upcoming"
                    ? "text-forge-text-tertiary"
                    : step.state === "current"
                      ? "font-semibold text-forge-text"
                      : "text-forge-text"
                }`}
              >
                {t(step.label)}
              </span>
            </li>
          ))}
        </ol>

        <AnimatePresence mode="wait">
          <motion.p
            key={displayText}
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            transition={sceneTransition}
            role="status"
            aria-live="polite"
            className="mt-6 min-h-[1.5em] text-forge-2 text-forge-text-secondary"
          >
            {t(displayText)}
          </motion.p>
        </AnimatePresence>
      </GlassCard>
    </div>
  );
}
