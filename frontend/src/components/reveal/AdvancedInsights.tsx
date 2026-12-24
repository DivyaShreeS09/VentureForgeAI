import { GlassCard, type GlassCardGlow } from "../../primitives/GlassCard";
import type { AdvancedInsight, AdvancedInsights as AdvancedInsightsData } from "../../types/api";
import { ScoreInfoButton } from "./ScoreInfo";

const CONFIDENCE_LABEL: Record<AdvancedInsight["confidence"], string> = {
  high: "High confidence",
  medium: "Medium confidence",
  low: "Low confidence",
};

function InsightCard({ title, glow, insight }: { title: string; glow: GlassCardGlow; insight: AdvancedInsight }) {
  return (
    <GlassCard glow={glow} className="p-5">
      <div className="flex items-center gap-2">
        <p className="forge-eyebrow text-forge-3">{title}</p>
        <ScoreInfoButton factors={insight.factors} interpretation={insight.interpretation} improve={insight.improve} />
      </div>
      <p className="forge-metric mt-2 font-forge-sans text-forge-5 font-bold text-forge-text">
        {insight.score}
        <span className="text-forge-1 text-forge-helper">/100</span>
      </p>
      <p className="forge-body mt-1 text-forge-2">{insight.label}</p>
      <p className="forge-muted mt-1 text-forge-1">{insight.explanation}</p>
      <p className="forge-muted mt-2 text-forge-1">{CONFIDENCE_LABEL[insight.confidence]}</p>
    </GlassCard>
  );
}

/** The calibrated scores (backend/app/services/advanced_insight_scoring.py), collapsed by
 * default, each with a plain-language explanation. */
export function AdvancedInsights({ insights }: { insights: AdvancedInsightsData | null }) {
  if (!insights) return null;

  return (
    <section id="section-advanced-insights" className="mx-auto w-full max-w-[1100px] scroll-mt-16 px-6 py-8 forge-sm:px-10">
      <details className="group">
        <summary className="cursor-pointer list-none">
          <div className="flex items-center gap-3">
            <p className="forge-eyebrow text-forge-helper">Advanced Insights</p>
            <span aria-hidden="true" className="text-forge-1 text-forge-helper transition-transform group-open:rotate-90">
              ▸
            </span>
          </div>
          <p className="forge-muted mt-1 text-forge-1">
            The underlying model and rubric signals behind this analysis — optional detail, not required reading.
          </p>
        </summary>
        <div className="mt-6 grid grid-cols-1 gap-4 forge-sm:grid-cols-3">
          <InsightCard title="Funding Readiness" glow="accent" insight={insights.funding_readiness} />
          <InsightCard title="Historical Pattern Signal" glow="accent-2" insight={insights.historical_pattern} />
          <InsightCard title="Industry Signal" glow="accent-3" insight={insights.industry_signal} />
        </div>
        <p className="forge-muted mt-4 text-forge-1">
          These signals compare the wording and answers of this idea with past startups in the training data, mostly technology companies. They are not forecasts of success, and they were not trained on Indian outcome data.
        </p>
      </details>
    </section>
  );
}
