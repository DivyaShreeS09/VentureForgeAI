import { useReducedMotion, type Transition } from "framer-motion";

/**
 * Exactly three motion tiers exist in
 * this product. No component may define an inline duration or easing curve; every
 * animated element imports one of these three presets.
 */
export const motionTiers = {
  micro: { duration: 0.12, ease: [0.4, 0, 0.2, 1] } satisfies Transition,
  scene: { duration: 0.28, ease: [0.16, 1, 0.3, 1] } satisfies Transition,
  threshold: { duration: 0.56, ease: [0.16, 1, 0.3, 1] } satisfies Transition,
} as const;

export type MotionTier = keyof typeof motionTiers;

/** With reduced motion, scene and threshold changes become a 150 ms crossfade; micro states
 * stay, since they carry meaning. Components use this hook and never read the media query
 * themselves. */
export function useMotionTier(tier: MotionTier): Transition {
  const reduced = useReducedMotion();
  if (!reduced) return motionTiers[tier];
  if (tier === "micro") return motionTiers.micro;
  return { duration: 0.15, ease: "linear" };
}
