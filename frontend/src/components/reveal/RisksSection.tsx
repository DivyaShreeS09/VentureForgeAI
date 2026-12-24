import { GlassCard } from "../../primitives/GlassCard";
import type { BusinessPlan } from "../../types/api";
import { ShowMoreButton, useShowMore } from "./ShowMore";

/** Product Architecture Correction — Section: Risks and How to Reduce Them. Each risk carries
 * RISK / WHY IT MATTERS / WHAT YOU CAN DO NOW — never a bare red/yellow/green score with no
 * explanation. Reuses app.analysis.planning.risks (already this exact shape internally) rather
 * than a second risk-generation system. Founder Results Compression: shows only the top 3 risks
 * (already ranked/ordered by the backend) up front — a long risk list read as an investor-style
 * wall of concerns rather than a short, scannable "biggest risks" list. */
export function RisksSection({ plan }: { plan: BusinessPlan }) {
  const { visible, setExpanded, hiddenCount } = useShowMore(plan.risks, 3);
  if (plan.risks.length === 0) return null;

  return (
    <section id="section-risks" className="mx-auto w-full max-w-[1100px] scroll-mt-16 px-6 py-8 forge-sm:px-10">
      <p className="forge-eyebrow text-forge-risk">Biggest Risks</p>
      <h2 className="forge-section-title mt-3 max-w-[28ch] text-balance font-forge-sans text-forge-5 font-bold leading-[1.25]">
        What could go wrong, and what to do about it
      </h2>
      <div className="mt-6 grid grid-cols-1 gap-4 forge-sm:grid-cols-2">
        {visible.map((r, i) => (
          <GlassCard key={i} interactive glow="ruby" topAccent className="p-5">
            <p className="text-forge-1 font-medium uppercase tracking-[0.1em] text-forge-risk">
              <span className="forge-anchor-dot text-forge-rose" aria-hidden="true" />
              Risk
            </p>
            <p className="forge-card-title mt-1 text-forge-3">{r.risk}</p>
            <div className="mt-3 space-y-2">
              <div>
                <p className="text-forge-1 uppercase tracking-[0.1em] text-forge-helper">Why it matters</p>
                <p className="forge-body mt-1 text-forge-2">{r.why_it_matters}</p>
              </div>
              <div>
                <p className="text-forge-1 uppercase tracking-[0.1em] text-forge-helper">What you can do now</p>
                <p className="forge-body mt-1 text-forge-2">{r.what_you_can_do_now}</p>
              </div>
            </div>
          </GlassCard>
        ))}
      </div>
      <ShowMoreButton hiddenCount={hiddenCount} onClick={() => setExpanded(true)} itemLabel="more risks" />
    </section>
  );
}
