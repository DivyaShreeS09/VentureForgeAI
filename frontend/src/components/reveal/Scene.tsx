import type { ReactNode } from "react";
import { motion } from "framer-motion";
import { useMotionTier } from "../../motion/transitions";

interface Props {
  eyebrow: string;
  children: ReactNode;
}

/** One section of the report. It fades in on mount, not on scroll: scroll-triggered sections
 * stay invisible to full-page capture and to keyboard users. */
export function Scene({ eyebrow, children }: Props) {
  const transition = useMotionTier("threshold");
  return (
    <motion.section
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={transition}
      className="mx-auto flex w-full max-w-[1100px] flex-col px-6 py-8 forge-sm:px-10"
    >
      <p className="forge-eyebrow tracking-[0.25em] text-forge-label">{eyebrow}</p>
      <div className="mt-4">{children}</div>
    </motion.section>
  );
}
