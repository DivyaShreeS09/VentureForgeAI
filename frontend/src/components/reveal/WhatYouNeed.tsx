/* eslint-disable jsx-a11y/no-redundant-roles -- Explicit list roles preserve Safari accessibility when Tailwind resets list styles. */
import { GlassCard } from "../../primitives/GlassCard";
import type { BusinessPlan } from "../../types/api";

function NeedList({ title, items, accent }: { title: string; items: string[]; accent: string }) {
  if (items.length === 0) return null;
  return (
    <GlassCard className="p-6">
      <p className="forge-card-title">{title}</p>
      <ul role="list" className="mt-2 space-y-1.5">
        {items.map((item) => (
          <li key={item} className="forge-body flex gap-2 text-forge-2">
            <span aria-hidden="true" className={`mt-0.5 ${accent}`}>•</span>
            {item}
          </li>
        ))}
      </ul>
    </GlassCard>
  );
}

/** What to buy, learn and arrange, and who to involve, for this kind of business. */
export function WhatYouNeed({ plan }: { plan: BusinessPlan }) {
  const need = plan.what_you_need;
  if (!need) return null;

  return (
    <section id="section-what-you-need" className="mx-auto w-full max-w-[1100px] scroll-mt-16 px-6 py-8 forge-sm:px-10">
      <p className="forge-eyebrow text-forge-label">What You Need to Start</p>
      <h2 className="forge-section-title mt-3 max-w-[28ch] text-balance font-forge-sans text-forge-5 font-bold leading-[1.25]">
        Concretely, here's what to line up
      </h2>

      <div className="mt-6 grid grid-cols-1 gap-4 forge-sm:grid-cols-2">
        <NeedList title="Things to buy" items={need.to_buy} accent="text-forge-gold" />
        <NeedList title="Things to learn" items={need.to_learn} accent="text-forge-cyan" />
        <NeedList title="Things to arrange" items={need.to_arrange} accent="text-forge-info" />
        <NeedList title="People/services to consider" items={need.people_services} accent="text-forge-accent-2-tint" />
      </div>

      {need.build_path_options && need.build_path_options.length > 0 && (
        <GlassCard interactive glow="accent-2" className="mt-4 p-6">
          <p className="forge-card-title">If you don't have this skill yet</p>
          <ul role="list" className="mt-2 space-y-1.5">
            {need.build_path_options.map((option) => (
              <li key={option} className="forge-body text-forge-2">{option}</li>
            ))}
          </ul>
        </GlassCard>
      )}

      {need.compliance_note && (
        <p className="forge-muted mt-4 text-forge-1">{need.compliance_note}</p>
      )}
    </section>
  );
}
