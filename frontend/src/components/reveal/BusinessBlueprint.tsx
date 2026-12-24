import { GlassCard } from "../../primitives/GlassCard";
import type { BusinessPlan } from "../../types/api";

/** Product Architecture Correction — Section 2: 3-5 concise cards answering "what is this,
 * concretely?" Every value is read directly from what the founder already told us (target
 * customer, problem/need) or a track-templated starting model / sales channel — never a
 * fabricated claim about this specific venture. */
export function BusinessBlueprint({ plan }: { plan: BusinessPlan }) {
  const { blueprint } = plan;
  const cards = [
    { label: "Target customer", value: blueprint.target_customer },
    { label: "Problem / need", value: blueprint.problem_or_need },
    { label: "Recommended starting model", value: blueprint.recommended_starting_model },
    { label: "Sales channel", value: blueprint.sales_channel },
    ...(blueprint.where_to_find_customers ? [{ label: "Where to find customers", value: blueprint.where_to_find_customers }] : []),
    ...(blueprint.sourcing_guidance ? [{ label: "Where to source materials", value: blueprint.sourcing_guidance }] : []),
  ];

  return (
    <section id="section-blueprint" className="mx-auto w-full max-w-[1100px] scroll-mt-16 px-6 py-8 forge-sm:px-10">
      <p className="forge-eyebrow text-forge-violet">Your Business Blueprint</p>
      <h2 className="forge-section-title mt-3 max-w-[28ch] text-balance font-forge-sans text-forge-5 font-bold leading-[1.25]">
        What this business actually is
      </h2>
      <div className="mt-6 grid grid-cols-1 gap-4 forge-sm:grid-cols-2">
        {cards.map((card) => (
          <GlassCard key={card.label} className="p-5">
            <p className="text-forge-1 uppercase tracking-[0.1em] text-forge-helper">{card.label}</p>
            <p className="forge-body mt-2 text-forge-2">{card.value}</p>
          </GlassCard>
        ))}
      </div>
    </section>
  );
}
