import { motion } from "framer-motion";
import { GlassCard } from "../../primitives/GlassCard";
import type { BusinessPlan } from "../../types/api";
import { useMotionTier } from "../../motion/transitions";

/** One concrete next action, the sequence that follows it, and what success looks like. */
export function WhatToDoNext({ plan }: { plan: BusinessPlan }) {
  const stagger = useMotionTier("scene");
  const hasFirstActions = plan.do_this_first.length > 0;
  const hasRoadmap = plan.roadmap.length > 0;

  if (!hasFirstActions && !hasRoadmap) return null;

  return (
    <section id="section-what-to-do-next" className="mx-auto w-full max-w-[1100px] scroll-mt-16 px-6 py-8 forge-sm:px-10">
      <p className="forge-eyebrow text-forge-ember">
        What To Do Next
        <span className="forge-section-accent text-forge-ember" aria-hidden="true" />
      </p>
      <h2 className="forge-title-gold mt-3 max-w-[28ch] text-balance font-forge-sans text-forge-5 font-bold leading-[1.25]">
        Do this first, then follow this sequence
      </h2>

      {hasFirstActions && (
        <>
          <p className="forge-eyebrow mt-8 text-forge-1 tracking-[0.1em] text-forge-gold">Do this first</p>
          <motion.div
            initial="hidden"
            animate="show"
            variants={{ hidden: {}, show: { transition: { staggerChildren: 0.08 } } }}
            className="mt-4 grid grid-cols-1 gap-4 forge-lg:grid-cols-3"
          >
            {plan.do_this_first.map((item, index) => {
              const { action, why, done } = item;
              return (
                <motion.div key={item.action} variants={{ hidden: { opacity: 0, y: 10 }, show: { opacity: 1, y: 0, transition: stagger } }}>
                  <GlassCard interactive glow="accent" className="flex h-full flex-col p-5">
                    <span
                      aria-hidden="true"
                      className="pointer-events-none absolute -right-2 -top-6 select-none font-forge-sans text-[7rem] font-bold leading-none text-forge-ember opacity-[0.05]"
                    >
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    <p className="forge-metric forge-action-glow relative font-forge-sans text-forge-6 font-bold">
                      {String(index + 1).padStart(2, "0")}
                    </p>
                    <p className="forge-card-title relative mt-2 font-semibold">{action}</p>
                    <p className="forge-eyebrow mt-3 text-forge-1 tracking-[0.1em] text-forge-gold">Why</p>
                    <p className="forge-body mt-1 text-forge-2">{why}</p>
                    <p className="forge-eyebrow mt-3 text-forge-1 tracking-[0.1em] text-forge-emerald">What success looks like</p>
                    <p className="forge-body mt-1 text-forge-2">{done}</p>
                  </GlassCard>
                </motion.div>
              );
            })}
          </motion.div>
        </>
      )}

      {hasRoadmap && (
        <>
          <p className="forge-eyebrow mt-10 text-forge-1 tracking-[0.1em] text-forge-gold">Then follow this sequence</p>
          <motion.div
            initial="hidden"
            animate="show"
            variants={{ hidden: {}, show: { transition: { staggerChildren: 0.08 } } }}
            className="mt-4 grid grid-cols-1 gap-4 forge-sm:grid-cols-2 forge-lg:grid-cols-4"
          >
            {plan.roadmap.map((period) => {
              const goal = period.goal;
              const expectedOutcome = period.expected_outcome || null;
              return (
                <motion.div key={period.period} variants={{ hidden: { opacity: 0, y: 10 }, show: { opacity: 1, y: 0, transition: stagger } }}>
                  <GlassCard interactive glow="accent-2" className="h-full p-5">
                    <p className="text-forge-1 font-medium uppercase tracking-[0.1em] text-forge-label">{period.period}</p>
                    <p className="forge-card-title mt-2 text-forge-3">{goal}</p>
                    <ul className="mt-3 flex flex-col gap-2">
                      {period.actions.map((action, i) => (
                        <li key={i} className="forge-body text-forge-2">
                          · {action}
                        </li>
                      ))}
                    </ul>
                    {expectedOutcome && (
                      <div className="mt-4 border-t border-forge-text/[.08] pt-3">
                        <p className="text-forge-1 uppercase tracking-[0.1em] text-forge-helper">What success looks like</p>
                        <p className="forge-body mt-1 text-forge-2">{expectedOutcome}</p>
                      </div>
                    )}
                  </GlassCard>
                </motion.div>
              );
            })}
          </motion.div>
        </>
      )}
    </section>
  );
}
