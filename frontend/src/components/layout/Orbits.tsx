const RINGS = [
  { inset: "0%", time: "90s", dot: "var(--chart-1)" },
  { inset: "14%", time: "64s", dot: "var(--forge-accent-2)", reverse: true },
  { inset: "29%", time: "44s", dot: "#b87a4a" },
];

/** Three tilted rings, each carrying one small metal bead. Decoration only. */
export function Orbits({ className = "" }: { className?: string }) {
  return (
    <div aria-hidden="true" className={className} style={{ transform: "rotate(-20deg) scaleY(0.36)" }}>
      {RINGS.map((ring) => (
        <div
          key={ring.inset}
          className={`orbit absolute rounded-full border ${ring.reverse ? "orbit-reverse" : ""}`}
          style={{ inset: ring.inset, borderColor: "var(--sky-ring)", "--orbit-time": ring.time } as React.CSSProperties}
        >
          <span className="absolute left-1/2 top-0 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full" style={{ background: `radial-gradient(circle at 35% 30%, #fff, ${ring.dot} 60%)` }} />
        </div>
      ))}
    </div>
  );
}
