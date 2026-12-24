import { GlassCard } from "../../primitives/GlassCard";
import type { BusinessPlan } from "../../types/api";
import { highlightKeywords } from "../../utils/highlightKeywords";

/** The facts the founder gave, plus one verdict: `business_plan.business_path.recommendation`.
 * Model scores appear only under Advanced Insights. */
export function ExecutiveCommandCenter({
  startupName,
  plan,
}: {
  startupName: string | null;
  plan: BusinessPlan | null;
}) {
  const capital = plan?.money_plan.available_capital;
  const budgetText =
    capital?.amount != null
      ? `${capital.amount.toLocaleString(undefined, { maximumFractionDigits: 0 })}${capital.currency ? ` ${capital.currency}` : ""}`
      : null;

  const headline = plan?.short_verdict?.headline;
  const action = plan?.short_verdict?.action;

  // Each snapshot field gets its own semantic label color instead of a
  // uniform purple, so the card reads as distinct pieces of information rather than one flat list.
  const glanceTiles = [
    { label: "Business type", value: plan?.business_type_label ?? null, labelClass: "text-forge-label" },
    { label: "Current stage", value: plan?.current_stage_label ?? null, labelClass: "text-forge-cyan" },
    { label: "Founder situation", value: plan?.founder_situation ?? null, labelClass: "text-forge-info" },
    { label: "Location", value: plan?.location_context ?? null, labelClass: "text-forge-accent-2-tint" },
    { label: "Starting budget", value: budgetText, labelClass: "text-forge-gold" },
  ].filter((tile) => tile.value);

  return (
    <section id="section-command-center" className="mx-auto flex w-full max-w-[1100px] flex-col px-6 pb-8 pt-20 forge-sm:px-10 lg:pt-12">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        {/* The project title is the one place a gradient treatment is warranted — the founder's own
            venture name is the emotional focal point of this entire screen. Cosmic Command-Center
            restoration: bright white-to-gold sheen with a warm glow, matching the rest of the dark
            starfield theme's premium/cinematic identity. */}
        <h1
          className="forge-title-gold text-balance font-forge-sans text-forge-7 font-bold leading-[1.05] tracking-tight forge-sm:text-forge-8"
        >
          {startupName ?? "Your Venture"}
        </h1>
      </div>

      {/* Part 1 (short, powerful top summary): the hero position gets a genuinely short verdict
          (~1 sentence + optional action) instead of the fuller, multi-clause planning text that
          used to live here — that fuller text (business_path.recommendation) is not deleted, it
          now lives in the Business Path section below, where a founder reading for detail expects
          it. */}
      {headline && (
        <div className="mt-5 max-w-[62ch]">
          <p className="text-balance font-forge-sans text-forge-5 font-medium leading-[1.35] text-forge-warm">
            {highlightKeywords(headline)}
          </p>
          {action && (
            <p className="mt-2 text-balance text-forge-3 font-medium text-forge-2">{action}</p>
          )}
        </div>
      )}

      {/* Was a single flex-wrap row that left large dead space on wide
          screens when only 2-3 fields were present (the "giant empty card" problem). A responsive
          grid fills the card intentionally regardless of how many fields exist, and each field now
          carries its own semantic label color instead of one uniform purple. */}
      {glanceTiles.length > 0 && (
        <GlassCard interactive glow="accent-2" className="mt-8 grid grid-cols-2 gap-x-8 gap-y-5 px-6 py-6 forge-sm:px-8 forge-md:grid-cols-3">
          {glanceTiles.map((tile) => (
            <div key={tile.label}>
              <p className={`forge-eyebrow ${tile.labelClass}`}>{tile.label}</p>
              <p className="forge-section-title mt-1.5 font-forge-sans text-forge-4 font-semibold">{tile.value}</p>
            </div>
          ))}
        </GlassCard>
      )}

      {/* A physically-dependent business that picked a
          broader location scope than its track assumes (e.g. "Online / worldwide" for a
          physical_local venture) gets this one disclosed assumption, rather than silently being
          reasoned about as if it were a location-independent online business. */}
      {plan?.location_scope_note && (
        <p className="mt-4 max-w-[62ch] text-forge-1 italic text-forge-text-tertiary">{plan.location_scope_note}</p>
      )}
    </section>
  );
}
