import { Link } from "react-router-dom";
import { Emblem } from "./Emblem";

interface Props {
  to?: string;
  large?: boolean;
  label?: string;
  className?: string;
  /** Replaces the link, for a screen that asks before leaving. */
  onClick?: () => void;
}

/** The emblem and name; the same lockup on every screen that shows it. */
export function Wordmark({ to = "/", large = false, label, className = "", onClick }: Props) {
  return (
    <Link
      to={to}
      aria-label={label}
      onClick={(e) => {
        if (!onClick) return;
        e.preventDefault();
        onClick();
      }}
      className={`inline-flex items-center gap-2.5 whitespace-nowrap font-bold tracking-tight text-forge-text ${large ? "text-forge-4 sm:text-forge-5" : "text-forge-2 sm:text-forge-3"} ${className}`}
    >
      <Emblem className={large ? "h-12 w-12 sm:h-14 sm:w-14" : "h-10 w-10"} />
      <span>VentureForge<span className="text-forge-gold">AI</span></span>
    </Link>
  );
}
