/** Progress through the questions as stars joined by a line; the text above states the count. */
export function Constellation({ total, reached }: { total: number; reached: number }) {
  const at = (i: number): [number, number] => [12 + (i * 276) / Math.max(total - 1, 1), 20 + (i % 2 ? -8 : 8)];
  const line = (to: number) => Array.from({ length: to + 1 }, (_, i) => at(i).join(",")).join(" ");
  return (
    <svg viewBox="0 0 300 40" className="mb-6 h-10 w-72" aria-hidden="true">
      <polyline points={line(total - 1)} fill="none" className="stroke-forge-text/20" strokeWidth="1.5" />
      <polyline points={line(reached)} fill="none" className="stroke-forge-accent" strokeWidth="2" />
      {Array.from({ length: total }, (_, i) => {
        const [x, y] = at(i);
        return <circle key={i} cx={x} cy={y} r={i === reached ? 7 : 4.5} className={i <= reached ? "fill-forge-accent" : "fill-forge-surface-2 stroke-forge-text/40"} />;
      })}
    </svg>
  );
}
