/* eslint-disable jsx-a11y/no-redundant-roles -- Explicit list roles preserve Safari accessibility when Tailwind resets list styles. */
import { GlassCard, type GlassCardGlow } from "../../primitives/GlassCard";
import type { FounderDashboard as FounderDashboardData } from "../../types/api";
import { ScoreInfoButton } from "./ScoreInfo";

// Each score gets its own distinct semantic accent (gold/emerald/cyan/
// violet) instead of four near-identical purple rings, so the dashboard reads as five different
// measurements at a glance rather than one repeated shape. `glow` drives GlassCard's raised
// internal-surface tint too, so the card's own lighting matches its ring instead of only the
// number/ring being colored inside an otherwise identical rectangle.
const SCORE_TILES: { key: keyof Pick<FounderDashboardData, "opportunity_score" | "budget_fit_score" | "launch_readiness_score" | "growth_potential_score">; label: string; description: string; color: string; glow: GlassCardGlow }[] = [
  { key: "opportunity_score", label: "Opportunity", description: "How promising this looks given your business type, location, and budget fit.", color: "var(--forge-gold)", glow: "accent" },
  { key: "budget_fit_score", label: "Budget Fit", description: "How well your available budget fits the smallest realistic version of this business.", color: "var(--forge-emerald)", glow: "emerald" },
  { key: "launch_readiness_score", label: "Launch Readiness", description: "How prepared you currently are to begin the next stage — separate from opportunity.", color: "var(--forge-cyan)", glow: "accent-3" },
  { key: "growth_potential_score", label: "Growth Potential", description: "Potential to increase customers or revenue once the model is proven.", color: "var(--forge-accent-2)", glow: "accent-2" },
];

function ScoreRing({ value, color }: { value: number; color: string }) {
  const radius = 34;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference * (1 - value / 100);
  return (
    <svg viewBox="0 0 80 80" className="h-20 w-20 -rotate-90" aria-hidden="true">
      <circle cx="40" cy="40" r={radius} fill="none" stroke="var(--forge-surface-2)" strokeWidth="8" />
      <circle
        cx="40"
        cy="40"
        r={radius}
        fill="none"
        stroke={color}
        strokeWidth="8"
        strokeLinecap="round"
        strokeDasharray={circumference}
        strokeDashoffset={offset}
      />
    </svg>
  );
}

/** Four scores calculated from `business_plan` (backend/app/analysis/founder_dashboard.py). They
 * are labelled an assessment, not AI output. Opportunity and readiness stay separate because
 * one can be high while the other is low. */
export function FounderDashboard({ dashboard }: { dashboard: FounderDashboardData }) {
  return (
    <section id="section-dashboard-scores" className="mx-auto w-full max-w-[1100px] scroll-mt-16 px-6 py-8 forge-sm:px-10">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <p className="forge-eyebrow text-forge-label">{dashboard.label}</p>
          <h2 className="forge-section-title mt-3 max-w-[32ch] text-balance font-forge-sans text-forge-5 font-bold leading-[1.25]">
            How this idea looks right now
          </h2>
        </div>
        <p className="forge-muted max-w-[32ch] text-forge-1">{dashboard.label_note}</p>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-4 forge-sm:grid-cols-2 forge-lg:grid-cols-4">
        {SCORE_TILES.map((tile) => (
          <GlassCard key={tile.key} interactive glow={tile.glow} className="flex flex-col items-center gap-3 p-6 text-center">
            <div className="relative flex items-center justify-center">
              <ScoreRing value={dashboard[tile.key]} color={tile.color} />
              <span
                className="forge-metric absolute font-forge-sans text-forge-4 font-bold text-forge-heading"
                style={{ filter: `drop-shadow(0 0 10px ${tile.color}66)` }}
              >
                {dashboard[tile.key]}
              </span>
            </div>
            <div className="flex items-center gap-2">
              <p className="forge-card-title font-semibold">{tile.label}</p>
              {dashboard.score_details?.[tile.key] && (
                <ScoreInfoButton
                  factors={dashboard.score_details[tile.key].factors}
                  why={dashboard.score_details[tile.key].why}
                  improve={dashboard.score_details[tile.key].improve}
                />
              )}
            </div>
            <p className="forge-muted text-forge-1">{tile.description}</p>
          </GlassCard>
        ))}
      </div>

      {/* Founder Output Audit + Experience Reorganization: this card used to also list
          `dashboard.strengths` (the same top-3 `why_this_could_work[].advantage` sentences shown,
          in full, with status labels, by WhyAndWhatToCheck's "What's genuinely promising here" a
          few sections later — traced and confirmed byte-identical). Keeping only the verdict
          sentence here avoids showing the same 3 sentences twice on one page; the fuller version
          with context (status) still exists below. */}
      <GlassCard interactive glow="accent-2" topAccent className="mt-6 p-6">
        <p className="forge-eyebrow text-forge-label">Verdict</p>
        <p className="forge-body-strong mt-2 text-forge-3 font-medium leading-relaxed">{dashboard.verdict}</p>
      </GlassCard>

      <GlassCard interactive glow="accent" topAccent className="mt-4 p-6">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <p className="forge-eyebrow text-forge-gold">Funding Potential</p>
          <p className="forge-metric forge-money-glow font-forge-sans text-forge-6 font-bold">{dashboard.funding_potential_score}<span className="text-forge-3 opacity-70">/100</span></p>
        </div>
        <p className="forge-body mt-2 text-forge-2">{dashboard.funding_potential_note}</p>
        <p className="mt-3 text-forge-1 uppercase tracking-[0.1em] text-forge-helper">Most suitable route right now</p>
        <p className="forge-body mt-1 text-forge-2">{dashboard.funding_route}</p>
        {dashboard.funding_improvements.length > 0 && (
          <>
            <p className="mt-4 text-forge-1 uppercase tracking-[0.1em] text-forge-helper">What could improve this</p>
            <ul role="list" className="mt-2 space-y-1.5">
              {dashboard.funding_improvements.map((item) => (
                <li key={item} className="forge-body flex gap-2 text-forge-2">
                  <span aria-hidden="true" className="text-forge-info">•</span>
                  {item}
                </li>
              ))}
            </ul>
          </>
        )}
      </GlassCard>
    </section>
  );
}
