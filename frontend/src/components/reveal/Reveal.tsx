import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Analysis } from "../../types/api";
import { useLanguage } from "../../context/LanguageContext";
import { useCurrentSection, useRegisterCommandSections } from "../../primitives/CommandCapsule";
import { useRegisterDockAction } from "../../primitives/DockActions";
import { WorkflowTrace } from "./WorkflowTrace";
import { ExecutiveCommandCenter } from "./ExecutiveCommandCenter";
import { FounderDashboard } from "./FounderDashboard";
import { MoneyAndReality } from "./MoneyAndReality";
import { UnderstandingScene } from "./scenes/UnderstandingScene";
import { BusinessPath } from "./BusinessPath";
import { BusinessBlueprint } from "./BusinessBlueprint";
import { WhyAndWhatToCheck } from "./WhyAndWhatToCheck";
import { WhatYouNeed } from "./WhatYouNeed";
import { MoneyPlan } from "./MoneyPlan";
import { LiveEstimateCalculator } from "./LiveEstimateCalculator";
import { WhatToDoNext } from "./WhatToDoNext";
import { Checklist } from "./Checklist";
import { RisksSection } from "./RisksSection";
import { GrowthPossibilities } from "./GrowthPossibilities";
import { BetterIdeas } from "./BetterIdeas";
import { PitchDeck } from "./PitchDeck";
import { AiStrategistNotes } from "./AiStrategistNotes";
import { AdvancedInsights } from "./AdvancedInsights";
import { ContinueBuildingScene } from "./scenes/ContinueBuildingScene";

// The founder's plan leads. "What we understood" stays visible because correcting the industry
// changes the track, budget and risks.
const TOP_LEVEL_SECTIONS = [
  { id: "section-command-center", label: "Snapshot" },
  { id: "section-dashboard-scores", label: "Dashboard" },
  { id: "section-understanding", label: "What We Understood" },
  { id: "section-business-path", label: "Your Business Path" },
  { id: "section-what-to-do-next", label: "What To Do Next" },
  { id: "section-why-and-check", label: "Why & What to Check" },
  { id: "section-what-you-need", label: "What You Need" },
  { id: "section-money-plan", label: "Money Plan" },
  { id: "section-live-calculator", label: "Calculator" },
  { id: "section-checklist", label: "Launch Checklist" },
  { id: "section-risks", label: "Biggest Risks" },
  { id: "section-better-ideas", label: "Make It Better" },
  { id: "section-growth", label: "How This Can Grow" },
  { id: "section-pitch-deck", label: "Build Your Pitch" },
  { id: "section-ai-strategist", label: "AI Suggestions" },
  { id: "section-advanced-insights", label: "Advanced Insights" },
];

// Hoisted so its identity never changes across renders — kept out of the memoized dock-action
// object below purely for readability, not because a fresh `<svg>` element would itself be
// unstable (JSX elements are cheap to recreate); the action object as a whole still needs a
// stable reference (see the `useMemo` at its call site) or `useRegisterDockAction`'s effect
// re-fires on every render, which was found to make an entire test file hang.
const EXPORT_PDF_ICON = (
  <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
    <path d="M12 3v12m0 0-4-4m4 4 4-4" strokeLinecap="round" strokeLinejoin="round" />
    <path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

/** The report's sections and its main buttons: beside the text on a wide screen, and only the
 * buttons, fixed at the bottom, on a narrow one. */
function ReportContents({ actions }: { actions?: ReactNode }) {
  const { t } = useLanguage();
  const current = useCurrentSection();
  const [present, setPresent] = useState<typeof TOP_LEVEL_SECTIONS>([]);
  useEffect(() => setPresent(TOP_LEVEL_SECTIONS.filter((s) => document.getElementById(s.id))), []);
  return (
    <aside className="shrink-0 print:hidden xl:sticky xl:top-0 xl:h-[100dvh] xl:w-60 xl:overflow-y-auto xl:px-4 xl:py-12 xl:[scrollbar-width:thin]">
      <div className="fixed bottom-5 right-5 z-30 flex flex-row-reverse gap-3 xl:static xl:flex-col">{actions}</div>
      <nav aria-label={t("In this report")} className="mt-6 hidden xl:block">
        <p className="mb-2 px-3 text-forge-1 font-semibold text-forge-gold">{t("In this report")}</p>
        {present.map((s) => (
          <a key={s.id} href={`#${s.id}`} aria-current={current === s.id ? "true" : undefined} className={`flex min-h-[34px] items-center rounded-forge-md border-l-2 px-3 text-forge-1 transition-colors ${current === s.id ? "border-forge-accent bg-forge-accent/[.12] font-semibold text-forge-text" : "border-transparent text-forge-text-secondary hover:text-forge-text"}`}>{t(s.label)}</a>
        ))}
      </nav>
    </aside>
  );
}

/** The report, in the order a founder decides things: snapshot, path, next actions, the fuller
 * plan, money, checklist, risks, growth, pitch, then the calibrated scores (collapsed). */
export function Reveal({
  analysis,
  onReanalyze,
  reanalyzing,
  startupName = null,
  actions,
}: {
  analysis: Analysis;
  onReanalyze: () => void;
  reanalyzing: boolean;
  startupName?: string | null;
  /** Buttons kept in reach while reading. */
  actions?: ReactNode;
}) {
  const [correctedAnalysis, setCorrectedAnalysis] = useState<Analysis | null>(null);
  const effective = correctedAnalysis ?? analysis;
  const { mentor_interpretation: mentor, judge_summary } = effective;

  // Single page-level registration: `CommandCapsule`'s shared section list is replaced, not
  // merged, on every `useRegisterCommandSections` call, so exactly one place may own it.
  useRegisterCommandSections(TOP_LEVEL_SECTIONS);

  const exportPdf = useCallback(async () => {
    const { generateAnalysisPdf } = await import("../../utils/generatePdf");
    await generateAnalysisPdf(effective, startupName);
  }, [effective, startupName]);

  const canExportPdf = analysis.status === "COMPLETED" && Boolean(mentor);
  const dockAction = useMemo(
    () => (canExportPdf ? { id: "export-pdf", label: "Export PDF", icon: EXPORT_PDF_ICON, onClick: exportPdf } : null),

    [canExportPdf, exportPdf],
  );
  useRegisterDockAction(dockAction);

  if (analysis.status === "FAILED") {
    return (
      <main className="min-h-[100dvh] font-forge-sans">
        <div className="mx-auto max-w-[860px] px-6 py-20 forge-sm:px-10">
          <p role="alert" className="text-forge-3 text-forge-risk">
            Analysis failed: {analysis.error_message}
          </p>
          <div className="mt-8">
            <p className="forge-eyebrow tracking-[0.25em] text-forge-helper">Workflow Trace</p>
            <div className="mt-4">
              <WorkflowTrace trace={analysis.workflow_trace} />
            </div>
          </div>
        </div>
      </main>
    );
  }

  if (!mentor) {
    return (
      <main className="min-h-[100dvh] font-forge-sans">
        <div className="mx-auto max-w-[860px] px-6 py-20 forge-sm:px-10">
          <p className="text-forge-3 text-forge-desc">This analysis has no mentor interpretation to reveal.</p>
        </div>
      </main>
    );
  }

  const plan = effective.business_plan ?? null;
  const dashboard = effective.founder_dashboard ?? null;
  const growthItems = effective.strategic_opportunity?.future_expansion ?? [];

  return (
    <main className="min-h-[100dvh] font-forge-sans xl:flex">
      <div className="min-w-0 flex-1 pb-24">
      <ExecutiveCommandCenter startupName={startupName} plan={plan} />
      {dashboard && <FounderDashboard dashboard={dashboard} />}
      <div id="section-understanding">
        <UnderstandingScene
          analysisId={effective.id}
          mentor={mentor}
          positioning={judge_summary?.venture_positioning ?? null}
          onCorrected={setCorrectedAnalysis}
        />
      </div>
      {/* Founder Output Audit + Experience Reorganization: the required founder journey is
          snapshot -> question -> what's holding you back -> evidence -> WHAT TO DO NEXT -> then
          the fuller business plan (blueprint/what-you-need) -> money plan -> risks -> growth. This
          used to put 5 full sections (blueprint, why/check, what-you-need, money plan, calculator)
          between "here's your question/bottleneck" and "here's what to actually do about it" —
          reordered only (no logic/data change) so the founder reaches concrete next actions right
          after the question that motivates them, matching the required journey's step ordering. */}
      {plan && <BusinessPath plan={plan} />}
      {plan && <WhatToDoNext plan={plan} />}
      {plan && <BusinessBlueprint plan={plan} />}
      {plan && <WhyAndWhatToCheck plan={plan} />}
      {plan && <WhatYouNeed plan={plan} />}
      {plan && <MoneyPlan plan={plan} />}
      {plan && <LiveEstimateCalculator plan={plan} />}
      {plan && <Checklist plan={plan} />}
      {plan && <RisksSection plan={plan} />}
      <BetterIdeas
        items={effective.student3_outputs?.innovation_opportunities ?? []}
        currentStageLabel={plan?.current_stage_label ?? null}
      />
      <GrowthPossibilities items={growthItems} />
      <PitchDeck slides={effective.student3_outputs?.pitch_deck ?? []} />
      <AiStrategistNotes items={mentor.mentor_advice_items ?? []} plan={plan} />
      {/* The old recurring-per-customer revenue calculator only makes sense for a track where that
          model actually applies (SaaS/digital) — for every other track it shows a subscription
          formula and USD-denominated numbers that don't fit the business, which is exactly the
          "second, contradictory financial system" this rebuild removes from founder-facing output.
          Gated on the same track flag business_plan.py already computes; hidden entirely rather
          than shown alongside its own "doesn't fit" disclaimer. */}
      {plan?.recurring_revenue_model_appropriate && (
        <MoneyAndReality
          analysisId={effective.id}
          revenueEstimate={effective.revenue_estimate}
          marketIntelligence={effective.market_intelligence}
          currency={plan.money_plan.available_capital.currency}
          onSaved={setCorrectedAnalysis}
        />
      )}
      <AdvancedInsights insights={effective.advanced_insights ?? null} />
      <ContinueBuildingScene analysis={effective} onReanalyze={onReanalyze} reanalyzing={reanalyzing} startupName={startupName} />
      </div>
      <ReportContents actions={actions} />
    </main>
  );
}
