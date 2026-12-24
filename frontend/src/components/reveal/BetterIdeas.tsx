import { GlassCard, type GlassCardGlow } from "../../primitives/GlassCard";
import type { Student3InnovationOpportunity } from "../../types/api";
import { ShowMoreButton, useShowMore } from "./ShowMore";

const IDEA_ACCENT: GlassCardGlow[] = ["accent-3", "accent-2", "emerald"];

const CATEGORY_LABEL: Record<Student3InnovationOpportunity["category"], string> = {
  feature: "Feature idea",
  technical: "Technical improvement",
  operational: "Operational improvement",
  defensibility: "Why customers stay",
  ip_direction: "Ownership / IP direction",
};

// A founder who has already declared "Early Customers" or "Growing" has told us the concept is
// proven — matches business_plan.py's ESTABLISHED_STAGE_KEYS via the same clean label strings
// (see backend/app/analysis/founder_stage.py::STAGE_LABELS), never a second stage computation.
const ESTABLISHED_STAGE_LABELS = new Set(["Early Customers", "Growing"]);

/** Ways to improve the idea, best three first, each with how to tell whether it helped. The
 * framing line depends on the stage. */
export function BetterIdeas({ items, currentStageLabel }: { items: Student3InnovationOpportunity[]; currentStageLabel?: string | null }) {
  const { visible, setExpanded, hiddenCount } = useShowMore(items, 3);
  if (items.length === 0) return null;

  const isEstablished = currentStageLabel ? ESTABLISHED_STAGE_LABELS.has(currentStageLabel) : false;
  const framing = isEstablished
    ? "Here are improvements that could help your existing business work better."
    : "Here are improvements worth testing before you invest more.";

  return (
    <section id="section-better-ideas" className="mx-auto w-full max-w-[1100px] scroll-mt-16 px-6 py-8 forge-sm:px-10">
      <p className="forge-eyebrow text-forge-accent-3">
        Ways to Make Your Business Better
        <span className="forge-section-accent text-forge-accent-3" aria-hidden="true" />
      </p>
      <h2 className="forge-title-gold mt-3 max-w-[28ch] text-balance font-forge-sans text-forge-5 font-bold leading-[1.25]">
        {framing}
      </h2>

      <div className="mt-6 grid grid-cols-1 gap-4 forge-sm:grid-cols-2">
        {visible.map((item, i) => (
          <GlassCard key={item.opportunity} interactive glow={IDEA_ACCENT[i % IDEA_ACCENT.length]} topAccent className="p-5">
            <p className="forge-eyebrow text-forge-3">{CATEGORY_LABEL[item.category]}</p>
            <p className="forge-card-title mt-2 font-semibold">{item.opportunity}</p>
            <p className="forge-body mt-2 text-forge-2">{item.rationale}</p>
            <p className="forge-body mt-3 text-forge-helper">
              <span className="font-semibold">How you'd know it worked:</span> {item.validation_requirement}
            </p>
          </GlassCard>
        ))}
      </div>
      <ShowMoreButton hiddenCount={hiddenCount} onClick={() => setExpanded(true)} itemLabel="more ideas" />
    </section>
  );
}
