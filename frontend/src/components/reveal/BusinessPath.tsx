import { GlassCard } from "../../primitives/GlassCard";
import type { BusinessPlan } from "../../types/api";

/** The path from idea to launch: business type, stage, main constraint and one recommendation,
 * all from `business_plan`. */
export function BusinessPath({ plan }: { plan: BusinessPlan }) {
  const confirmedFacts = plan.evidence_summary?.confirmed_facts ?? [];
  const topAssumption = plan.evidence_summary?.key_assumptions?.[0] ?? null;

  return (
    <section id="section-business-path" className="mx-auto w-full max-w-[1100px] scroll-mt-16 px-6 py-8 forge-sm:px-10">
      <p className="forge-eyebrow text-forge-violet">Your Business Path</p>
      <h2 className="mt-3 max-w-[28ch] text-balance font-forge-sans text-forge-5 font-bold leading-[1.25] text-forge-heading">
        {plan.business_path.headline}
      </h2>
      {plan.business_path.recommendation && (
        <p className="forge-body mt-3 max-w-[62ch] text-forge-2">{plan.business_path.recommendation}</p>
      )}

      <div className="mt-6 grid grid-cols-1 gap-4 forge-sm:grid-cols-4">
        <GlassCard className="p-5">
          <p className="text-forge-1 uppercase tracking-[0.1em] text-forge-helper">Business type</p>
          <p className="mt-2 text-forge-3 font-medium text-forge-warm">{plan.business_type_label || "Not yet determined"}</p>
        </GlassCard>
        <GlassCard className="p-5">
          <p className="text-forge-1 uppercase tracking-[0.1em] text-forge-helper">Current stage</p>
          <p className="mt-2 text-forge-3 font-medium text-forge-warm">{plan.current_stage_label || "—"}</p>
        </GlassCard>
        <GlassCard className="p-5">
          <p className="text-forge-1 uppercase tracking-[0.1em] text-forge-helper">Next stage</p>
          <p className="mt-2 text-forge-3 font-medium text-forge-warm">{plan.next_stage_label || "—"}</p>
        </GlassCard>
        <GlassCard className="p-5">
          <p className="text-forge-1 uppercase tracking-[0.1em] text-forge-helper">Primary constraint</p>
          <p className="mt-2 text-forge-3 font-medium text-forge-warm">
            {plan.key_constraint ? plan.key_constraint.replaceAll("_", " ") : "Not specified"}
          </p>
        </GlassCard>
      </div>

      {plan.strategic_question && (
        <GlassCard interactive glow="accent-3" topAccent className="mt-6 p-6">
          <p className="forge-eyebrow text-forge-label">Your core strategic question right now</p>
          <p className="forge-body-strong mt-2 text-forge-3 leading-relaxed">{plan.strategic_question}</p>
        </GlassCard>
      )}

      {/* Founder Output Audit + Experience Reorganization: `strategic_bottleneck` used to be a
          small badge with only its label ("Biggest thing in your way: Retention...") — a term with
          no explanation of what it means or why it's the bottleneck right now. Promoted to its own
          card, in plain language first, matching required journey step 3 ("what is actually
          holding you back, explained in plain language"). Still the same deterministic value
          (business_plan.py's `strategic_bottleneck`), never a second computation. */}
      {plan.strategic_bottleneck?.label && (
        <GlassCard interactive glow="ember" topAccent className="mt-6 p-6">
          <p className="forge-eyebrow text-forge-ember">What's actually holding you back right now</p>
          <p className="forge-body-strong mt-2 text-forge-3 leading-relaxed">{plan.strategic_bottleneck.label}</p>
        </GlassCard>
      )}

      {(confirmedFacts.length > 0 || topAssumption) && (
        <div className="mt-6 grid grid-cols-1 gap-4 forge-sm:grid-cols-2">
          {confirmedFacts.length > 0 && (
            <GlassCard className="p-5">
              <p className="forge-eyebrow text-forge-emerald">What's already confirmed</p>
              <ul className="mt-2 space-y-1 text-forge-2">
                {confirmedFacts.map((fact) => (
                  <li key={fact}>{fact}</li>
                ))}
              </ul>
            </GlassCard>
          )}
          {topAssumption && (
            <GlassCard className="p-5">
              <p className="forge-eyebrow text-forge-helper">Your biggest open question</p>
              <p className="mt-2 text-forge-2">{topAssumption}</p>
              <a href="#section-risks" className="mt-3 inline-block text-forge-1 text-forge-accent-2 underline underline-offset-2">
                See the full risk breakdown ↓
              </a>
            </GlassCard>
          )}
        </div>
      )}
    </section>
  );
}
