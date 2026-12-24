import { GlassCard, type GlassCardGlow } from "../../primitives/GlassCard";
import type { BusinessPlan } from "../../types/api";
import { ShowMoreButton, useShowMore } from "./ShowMore";

interface MentorAdviceItem {
  domain: string;
  category: string;
  text: string;
}

/** The mentor model's advice, grouped so that inference, assumption, recommendation and
 * experiment stay distinguishable. The text is shown exactly as returned. */

type BriefingKey = "opportunity" | "risk" | "experiment" | "money" | "growth" | "evidence_needed";

const BRIEFING_SECTIONS: { key: BriefingKey; title: string; domains: string[] }[] = [
  { key: "opportunity", title: "The opportunity I see", domains: ["differentiation", "alternative_business_model"] },
  { key: "risk", title: "What I'd worry about most", domains: ["risk_mitigation"] },
  { key: "experiment", title: "The experiment I'd run first", domains: ["growth_experiment", "pilot_strategy"] },
  { key: "money", title: "The money decision I'd make", domains: ["pricing_rationale", "fundraising_guidance"] },
  { key: "growth", title: "The move with the most upside", domains: ["go_to_market", "customer_acquisition", "marketing", "feature_idea", "roadmap"] },
  { key: "evidence_needed", title: "What would change my mind", domains: ["execution_advice"] },
];

const CATEGORY_LABEL: Record<string, string> = {
  inference: "Inference",
  ai_recommendation: "AI Recommendation",
  market_assumption: "Assumption",
  experiment_suggestion: "Experiment",
};

const NOTE_ACCENT: GlassCardGlow[] = ["accent-2", "accent-3", "emerald"];

interface DynamicFallback {
  bestNextStep: string | null;
  biggestProblem: string | null;
  thisWeek: string[];
  warning: string | null;
}

/** Builds the four-part honest fallback briefing from signals this venture's own analysis already
 * computed — never invented text, never a static sentence repeated across every venture. Returns
 * `null`-valued fields (not fabricated placeholders) when a given source genuinely has nothing. */
function buildDynamicFallback(plan: BusinessPlan | null): DynamicFallback {
  if (!plan) return { bestNextStep: null, biggestProblem: null, thisWeek: [], warning: null };
  const topRisk = plan.risks[0];
  return {
    bestNextStep: plan.do_this_first[0]?.action ?? null,
    biggestProblem: plan.strategic_bottleneck?.label ?? null,
    // Starts at index 1 (No Repetition rule) — the first action is already shown as "Best next
    // step" above; repeating it here would be the exact same sentence in two cards on one screen.
    thisWeek: plan.do_this_first.slice(1, 4).map((item) => item.action),
    warning: topRisk ? `${topRisk.risk} — ${topRisk.what_you_can_do_now}` : null,
  };
}

function groupIntoBriefing(items: MentorAdviceItem[]): { section: (typeof BRIEFING_SECTIONS)[number]; items: MentorAdviceItem[] }[] {
  const remaining = [...items];
  const grouped = BRIEFING_SECTIONS.map((section) => {
    const matched: MentorAdviceItem[] = [];
    for (let i = remaining.length - 1; i >= 0; i -= 1) {
      if (section.domains.includes(remaining[i].domain)) {
        matched.push(remaining.splice(i, 1)[0]);
      }
    }
    return { section, items: matched.reverse() };
  }).filter((group) => group.items.length > 0);
  // Any domain not mapped above (schema may add one later) still reaches the founder rather than
  // silently vanishing — grouped under the last, most general briefing slot instead of being lost.
  if (remaining.length > 0) {
    const fallback = BRIEFING_SECTIONS[BRIEFING_SECTIONS.length - 1];
    grouped.push({ section: fallback, items: remaining });
  }
  return grouped;
}

export function AiStrategistNotes({ items, plan }: { items: MentorAdviceItem[]; plan: BusinessPlan | null }) {
  const briefing = groupIntoBriefing(items);
  const flatCards = briefing.flatMap(({ section, items: sectionItems }, groupIndex) =>
    sectionItems.map((item, i) => ({ section, item, glow: NOTE_ACCENT[(groupIndex + i) % NOTE_ACCENT.length] })),
  );
  // Founder Results Compression: shows the 3 strongest (i.e. first, since the backend already
  // orders these) safe items up front rather than every AI note at once.
  const { visible, setExpanded, hiddenCount } = useShowMore(flatCards, 3);
  const dynamicFallback = items.length === 0 ? buildDynamicFallback(plan) : null;
  const hasFallbackContent =
    dynamicFallback != null &&
    (dynamicFallback.bestNextStep || dynamicFallback.biggestProblem || dynamicFallback.thisWeek.length > 0 || dynamicFallback.warning);
  const fallback = hasFallbackContent ? dynamicFallback : null;

  return (
    <section id="section-ai-strategist" className="mx-auto w-full max-w-[1100px] scroll-mt-16 px-6 py-8 forge-sm:px-10">
      <p className="forge-eyebrow tracking-[0.25em] text-forge-accent-2">
        AI Suggestions
        <span className="forge-section-accent text-forge-accent-2" aria-hidden="true" />
      </p>
      <h2 className="forge-title-gold mt-3 max-w-[28ch] text-balance font-forge-sans text-forge-5 font-bold leading-[1.25]">
        A strategic briefing for this venture
      </h2>
      {fallback ? (
        <>
          <p className="forge-body mt-2 max-w-[65ch] text-forge-2">
            Built from your own analysis below — the live AI advisor didn't return extra notes for
            this run.
          </p>
          <div className="mt-6 grid grid-cols-1 gap-4 forge-sm:grid-cols-2">
            {fallback.bestNextStep && (
              <GlassCard interactive glow="accent-2" topAccent className="p-5">
                <p className="forge-eyebrow text-forge-3">Best next step</p>
                <p className="forge-body mt-2 text-forge-2">{fallback.bestNextStep}</p>
              </GlassCard>
            )}
            {fallback.biggestProblem && (
              <GlassCard interactive glow="accent-3" topAccent className="p-5">
                <p className="forge-eyebrow text-forge-3">Biggest problem to solve</p>
                <p className="forge-body mt-2 text-forge-2">{fallback.biggestProblem}</p>
              </GlassCard>
            )}
            {fallback.thisWeek.length > 0 && (
              <GlassCard interactive glow="emerald" topAccent className="p-5">
                <p className="forge-eyebrow text-forge-3">What to do this week</p>
                <ul className="forge-body mt-2 space-y-1.5 text-forge-2">
                  {fallback.thisWeek.map((line) => (
                    <li key={line} className="flex gap-2">
                      <span aria-hidden="true" className="text-forge-helper">•</span>
                      <span>{line}</span>
                    </li>
                  ))}
                </ul>
              </GlassCard>
            )}
            {fallback.warning && (
              <GlassCard interactive glow="ruby" topAccent className="p-5">
                <p className="forge-eyebrow text-forge-risk">Watch out for</p>
                <p className="forge-body mt-2 text-forge-2">{fallback.warning}</p>
              </GlassCard>
            )}
          </div>
        </>
      ) : items.length === 0 ? (
        <p className="forge-body mt-4 max-w-[65ch] text-forge-2">
          Additional AI strategic insights are unavailable for this analysis. Your personalized
          business plan above is based on the venture information you provided.
        </p>
      ) : (
        <>
          <p className="forge-body mt-2 max-w-[65ch] text-forge-2">
            Generated for this specific venture by the active AI provider, on top of (never
            replacing) the deterministic plan above.
          </p>
          <div className="mt-6 grid grid-cols-1 gap-4 forge-sm:grid-cols-2">
            {visible.map(({ section, item, glow }, i) => (
              <GlassCard key={`${section.key}-${item.domain}-${i}`} interactive glow={glow} topAccent className="p-5">
                <div className="flex items-start justify-between gap-3">
                  <p className="forge-eyebrow text-forge-3">
                    {section.title}
                  </p>
                  {CATEGORY_LABEL[item.category] && (
                    <span className="shrink-0 rounded-full border border-forge-surface-border px-2 py-0.5 text-[0.65rem] uppercase tracking-wide text-forge-helper">
                      {CATEGORY_LABEL[item.category]}
                    </span>
                  )}
                </div>
                <p className="forge-body mt-2 text-forge-2">{item.text}</p>
              </GlassCard>
            ))}
          </div>
          <ShowMoreButton hiddenCount={hiddenCount} onClick={() => setExpanded(true)} itemLabel="more AI suggestions" />
        </>
      )}
    </section>
  );
}
