import { AnimatePresence, motion } from "framer-motion";
import type { ReactNode } from "react";
import { useMotionTier, type MotionTier } from "./transitions";

interface SceneTransitionProps {
  /** Typically the route pathname — changing it triggers the exit/enter pair. */
  transitionKey: string;
  /** `scene` within an act, `threshold` between acts (see `tierForTransition`). Rendered once
   * around <Routes>: a layout of its own would unmount before it could animate out. */
  tier: MotionTier;
  children: ReactNode;
}

// The one shared route-transition implementation; no
// individual layout builds its own.
export function SceneTransition({ transitionKey, tier, children }: SceneTransitionProps) {
  const transition = useMotionTier(tier);

  return (
    <AnimatePresence mode="wait">
      <motion.div
        key={transitionKey}
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        transition={transition}
      >
        {children}
      </motion.div>
    </AnimatePresence>
  );
}
