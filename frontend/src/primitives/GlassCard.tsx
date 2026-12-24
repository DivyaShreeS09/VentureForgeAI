import { forwardRef, type ReactNode } from "react";
import { motion, type HTMLMotionProps } from "framer-motion";
import { useMotionTier } from "../motion/transitions";

export type GlassCardGlow = "accent" | "accent-2" | "accent-3" | "emerald" | "ruby" | "ember" | "blue" | "none";

export interface GlassCardProps extends Omit<HTMLMotionProps<"div">, "children"> {
  children?: ReactNode;
  /** Colours the shadow, and the top edge when `topAccent` is set. Mark one focal card with it. */
  glow?: GlassCardGlow;
  /** Lifts on hover; for cards that hold a control. */
  interactive?: boolean;
  topAccent?: boolean;
}

const GLOW: Record<GlassCardGlow, { shadow: string; edge: string }> = {
  accent: { shadow: "shadow-glow-forge-accent", edge: "var(--forge-gold)" },
  "accent-2": { shadow: "shadow-glow-forge-accent-2", edge: "var(--forge-violet)" },
  "accent-3": { shadow: "shadow-glow-forge-accent-3", edge: "var(--forge-cyan)" },
  emerald: { shadow: "shadow-glow-forge-emerald", edge: "var(--forge-emerald)" },
  ruby: { shadow: "shadow-glow-forge-ruby", edge: "var(--forge-rose)" },
  ember: { shadow: "shadow-glow-forge-accent", edge: "var(--forge-ember)" },
  blue: { shadow: "shadow-glow-forge-accent-3", edge: "var(--forge-blue-bright)" },
  none: { shadow: "", edge: "" },
};

/** A brushed-metal card that rises into place. Use `Panel` for the plain sections of a workspace. */
export const GlassCard = forwardRef<HTMLDivElement, GlassCardProps>(function GlassCard(
  { glow = "none", interactive = false, topAccent = false, className = "", children, ...rest },
  ref,
) {
  const entrance = useMotionTier("threshold");
  return (
    <motion.div
      ref={ref}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={entrance}
      className={`metal-panel relative overflow-hidden rounded-forge-lg ${GLOW[glow].shadow} ${interactive ? "hover-lift" : ""} ${className}`}
      {...rest}
    >
      {topAccent && glow !== "none" && (
        <span
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-[2px]"
          style={{ background: `linear-gradient(90deg, transparent, ${GLOW[glow].edge}, transparent)` }}
        />
      )}
      {children}
    </motion.div>
  );
});
