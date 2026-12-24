import { GlassCard } from "../../primitives/GlassCard";
import type { BusinessPlan } from "../../types/api";

/** Emergency Product Intelligence Rebuild — Sections 2 and 3: missing evidence must never be
 * silently converted into "you have no strength." An idea-stage founder gets up to 3 honestly-
 * labeled potential advantages (never presented as proven) and up to 4 concrete things worth
 * checking before committing money or time — replacing the old pattern where an unconfirmed
 * rubric dimension became a generic "biggest risk: traction." Every item is track-templated only
 * (see backend/app/analysis/business_plan.py) — never a fabricated fact about this specific venture. */
export function WhyAndWhatToCheck({ plan }: { plan: BusinessPlan }) {
  const { why_this_could_work, what_to_check } = plan;
  if (why_this_could_work.length === 0 && what_to_check.length === 0) return null;

  return (
    <section id="section-why-and-check" className="mx-auto w-full max-w-[1100px] scroll-mt-16 px-6 py-8 forge-sm:px-10">
      <div className="grid grid-cols-1 gap-8 forge-lg:grid-cols-2">
        <div>
          <p className="forge-eyebrow text-forge-emerald">Why this could work</p>
          <h2 className="forge-section-title mt-3 max-w-[26ch] text-balance font-forge-sans text-forge-5 font-bold leading-[1.25]">
            What's genuinely promising here
          </h2>
          <div className="mt-6 flex flex-col gap-3">
            {why_this_could_work.map((item) => (
              <GlassCard key={item.advantage} glow="emerald" className="p-5">
                <p className="forge-body text-forge-2">{item.advantage}</p>
                <p className="mt-2 text-forge-1 font-semibold uppercase tracking-[0.05em] text-forge-emerald">
                  <span className="forge-anchor-dot text-forge-emerald" aria-hidden="true" />
                  {item.status}
                </p>
              </GlassCard>
            ))}
          </div>
        </div>
        <div>
          <p className="forge-eyebrow text-forge-cyan">What needs to be checked</p>
          <h2 className="forge-section-title mt-3 max-w-[26ch] text-balance font-forge-sans text-forge-5 font-bold leading-[1.25]">
            Worth confirming before you commit
          </h2>
          <div className="mt-6 flex flex-col gap-3">
            {what_to_check.map((item) => {
              const [title, ...rest] = item.split(" — ");
              return (
                <GlassCard key={item} glow="accent-3" className="p-5">
                  <p className="forge-card-title">
                    <span className="forge-anchor-ring text-forge-cyan" aria-hidden="true" />
                    {title}
                  </p>
                  {rest.length > 0 && <p className="forge-body mt-1 text-forge-2">{rest.join(" — ")}</p>}
                </GlassCard>
              );
            })}
          </div>
        </div>
      </div>
    </section>
  );
}
