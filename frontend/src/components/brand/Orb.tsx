import { useId } from "react";

/** The assistant's mark: a glass sphere lit from within, with gold rings passing in front of and
 * behind it. The rings turn faster while it works. */
export function Orb({ className = "h-10 w-10", busy = false }: { className?: string; busy?: boolean }) {
  // Two copies on a page must not share gradient ids: a hidden first copy would blank the second.
  const id = useId();
  const time = busy ? "2.4s" : "16s";
  const rings = (front: boolean) =>
    [[-20, 47, false], [16, 42, true]].map(([tilt, radius, reverse]) => (
      <g key={String(tilt)} transform={`rotate(${tilt} 60 60)`} clipPath={`url(#${id}orb-${front ? "front" : "back"})`}>
        <g transform="translate(0 40.2) scale(1 0.33)">
          <circle cx="60" cy="60" r={Number(radius) + 8} fill="none" stroke="#e9ae3f" strokeOpacity="0.32" strokeWidth="1" />
          <g className={`orbit ${reverse ? "orbit-reverse" : ""}`} style={{ "--orbit-time": time, transformOrigin: "60px 60px" } as React.CSSProperties}>
            <circle cx="60" cy="60" r={Number(radius) + 8} fill="none" stroke={`url(#${id}orb-ring)`} strokeWidth="4.5" strokeDasharray="150 400" strokeLinecap="round" />
            <circle cx="60" cy="60" r={Number(radius) + 5} fill="none" stroke="#fff1c9" strokeOpacity="0.8" strokeWidth="1.5" strokeDasharray="90 400" />
          </g>
        </g>
      </g>
    ));
  return (
    <svg viewBox="0 0 120 120" className={className} aria-hidden="true">
      <defs>
        <radialGradient id={`${id}orb-core`} cx="0.36" cy="0.3" r="0.8">
          <stop offset="0" style={{ stopColor: "var(--orb-light)" }} />
          <stop offset="0.38" style={{ stopColor: "var(--orb-mid)" }} />
          <stop offset="0.8" style={{ stopColor: "var(--orb-deep)" }} />
          <stop offset="1" style={{ stopColor: "var(--orb-rim)" }} />
        </radialGradient>
        <radialGradient id={`${id}orb-glow`}>
          <stop offset="0.4" stopColor="#ffcf70" stopOpacity="0.5" />
          <stop offset="1" stopColor="#ffcf70" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={`${id}orb-ring`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#fff0c0" />
          <stop offset="0.5" stopColor="#f0b641" />
          <stop offset="1" stopColor="#b9731a" stopOpacity="0" />
        </linearGradient>
        <clipPath id={`${id}orb-back`}><rect x="-10" y="-10" width="140" height="70" /></clipPath>
        <clipPath id={`${id}orb-front`}><rect x="-10" y="60" width="140" height="70" /></clipPath>
      </defs>
      <circle cx="60" cy="60" r="46" fill={`url(#${id}orb-glow)`} />
      {rings(false)}
      <circle cx="60" cy="60" r="29" fill={`url(#${id}orb-core)`} />
      <path d="M38 52a24 24 0 0 1 30-14" fill="none" stroke="#fff" strokeOpacity="0.75" strokeWidth="2.5" strokeLinecap="round" />
      <path d="M42 74a24 24 0 0 0 36-2" fill="none" stroke="#ffd98a" strokeOpacity="0.6" strokeWidth="1.5" strokeLinecap="round" />
      {rings(true)}
    </svg>
  );
}
