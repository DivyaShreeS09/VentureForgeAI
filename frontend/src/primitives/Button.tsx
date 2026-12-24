import { forwardRef } from "react";
import { motion } from "framer-motion";
import { useMotionTier } from "../motion/transitions";

export type ButtonVariant = "primary" | "secondary" | "ghost";

// Native button drag/animation event handlers conflict with Framer Motion's own
// (differently-typed) props of the same name on `motion.button` — omitted here since
// this product never needs native drag events on a button.
type NativeButtonProps = Omit<
  React.ButtonHTMLAttributes<HTMLButtonElement>,
  "onDrag" | "onDragStart" | "onDragEnd" | "onAnimationStart" | "onAnimationEnd" | "onAnimationIteration"
>;

export interface ButtonProps extends NativeButtonProps {
  variant?: ButtonVariant;
}

/** The one button of the product. `primary` is the single forward action of a screen, `secondary`
 * an alternative beside it, `ghost` a quiet text action. */
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "primary", className = "", children, disabled, ...rest },
  ref,
) {
  const transition = useMotionTier("micro");

  const base =
    "relative inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-forge-md " +
    "px-6 py-3 text-forge-2 font-medium transition duration-200 " +
    "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 " +
    "focus-visible:outline-forge-accent-2 disabled:cursor-not-allowed";

  const variants: Record<ButtonVariant, string> = {
    // Disabled gold at low opacity reads as a stain, so it falls back to a plain outline.
    primary: disabled
      ? "border border-forge-text/[.16] bg-forge-text/[.05] text-forge-text-tertiary"
      : "metal-gold font-semibold hover:brightness-105",
    secondary: "metal-silver hover:brightness-105 disabled:opacity-50",
    ghost: "bg-transparent text-forge-text-secondary hover:bg-forge-text/[.07] hover:text-forge-text disabled:opacity-50",
  };

  return (
    <motion.button
      ref={ref}
      type="button"
      whileTap={disabled ? undefined : { scale: 0.97 }}
      transition={transition}
      disabled={disabled}
      className={`${base} ${variants[variant]} ${className}`}
      {...rest}
    >
      {children}
    </motion.button>
  );
});
