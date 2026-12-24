import { motion } from "framer-motion";
import { Emblem } from "../brand/Emblem";
import { Orbits } from "../layout/Orbits";
import { useMotionTier } from "../../motion/transitions";

const RADIUS = 88;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

export type ForgeCoreState = "running" | "done" | "error";

interface Props {
  state: ForgeCoreState;
  /** Real fraction (0-1) of real founder-facing stages reached so far — see stageOrder.ts.
   * Never a simulated timer. */
  progress: number;
}

/** The analysis in progress: one ring filled by the stages that have really finished. */
export function ForgeCore({ state, progress }: Props) {
  const transition = useMotionTier("threshold");
  const clamped = Math.max(0, Math.min(1, progress));
  const offset = CIRCUMFERENCE * (1 - clamped);
  const ringClass = state === "error" ? "stroke-forge-risk" : state === "done" ? "stroke-forge-confirmed" : "stroke-forge-accent-2";
  const running = state === "running";

  return (
    <div className="relative flex h-56 w-56 items-center justify-center">
      {running && <Orbits className="absolute -inset-14" />}
      <svg
        width="224"
        height="224"
        viewBox="0 0 224 224"
        aria-hidden="true"
      >
        <circle cx="112" cy="112" r={RADIUS} fill="none" className="stroke-forge-text/[.16]" strokeWidth="6" />
        <motion.circle
          cx="112"
          cy="112"
          r={RADIUS}
          fill="none"
          strokeWidth="6"
          strokeLinecap="round"
          strokeDasharray={CIRCUMFERENCE}
          initial={false}
          animate={{ strokeDashoffset: offset }}
          transition={transition}
          transform="rotate(-90 112 112)"
          className={ringClass}
        />
      </svg>
      <Emblem className="absolute h-16 w-16 opacity-90" />
    </div>
  );
}
