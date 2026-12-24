import { GlassCard, type GlassCardGlow } from "../../primitives/GlassCard";
import type { StrategicOpportunityItem } from "../../types/api";
import { ShowMoreButton, useShowMore } from "./ShowMore";

// Growth rotates through emerald -> cyan -> violet — expansion, evidence, and long-term
// positioning are all genuinely part of "how this grows," so the cards read as potential
// expanding outward through a small palette rather than one flat repeated color.
const GROWTH_ACCENT: GlassCardGlow[] = ["emerald", "accent-3", "accent-2"];

/** "Growth Possibilities": surfaces `strategic_opportunity.
 * future_expansion` (already track-appropriate — e.g. "Additional Locations," "Delivery, Catering,
 * or B2B Supply," "Membership or Subscription Loyalty Program" for a physical local business,
 * confirmed live) on the PRIMARY page instead of leaving genuinely good, business-type-aware
 * content buried three clicks deep inside the collapsed Deep Analysis -> Bigger Picture section.
 * No new backend logic — reuses the exact same, already-verified-correct data. */
export function GrowthPossibilities({ items }: { items: StrategicOpportunityItem[] }) {
  const { visible, setExpanded, hiddenCount } = useShowMore(items, 3);
  if (items.length === 0) return null;

  return (
    <section id="section-growth" className="mx-auto w-full max-w-[1100px] scroll-mt-16 px-6 py-8 forge-sm:px-10">
      <p className="forge-eyebrow text-forge-emerald">
        How This Can Grow
        <span className="forge-section-accent text-forge-emerald" aria-hidden="true" />
      </p>
      <h2 className="forge-title-gold mt-3 max-w-[28ch] text-balance font-forge-sans text-forge-5 font-bold leading-[1.25]">
        How this could grow once it's working
      </h2>

      <div className="mt-6 grid grid-cols-1 gap-4 forge-sm:grid-cols-2">
        {visible.map((item, i) => (
          <GlassCard key={item.opportunity} interactive glow={GROWTH_ACCENT[i % GROWTH_ACCENT.length]} topAccent className="p-5">
            <p className="forge-card-title font-semibold">{item.opportunity}</p>
            <p className="forge-body mt-2 text-forge-2">{item.reason}</p>
          </GlassCard>
        ))}
      </div>
      <ShowMoreButton hiddenCount={hiddenCount} onClick={() => setExpanded(true)} itemLabel="more growth directions" />
    </section>
  );
}
