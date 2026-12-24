export type Point = readonly [x: number, y: number];

/** One smooth line down through the points. Every bend leaves and arrives vertically, so it never
 * climbs: how far down the page it has reached is enough to know how much of it is lit. Also
 * returns points along each stretch, for the lights that travel on it. */
export function route(points: readonly Point[], steps = 14): { line: string; stretches: Point[][] } {
  let line = `M${points[0].join(" ")}`;
  const stretches = points.slice(1).map((b, i) => {
    const a = points[i];
    const bend = (b[1] - a[1]) * 0.5;
    line += `C${a[0]} ${a[1] + bend} ${b[0]} ${b[1] - bend} ${b[0]} ${b[1]}`;
    return Array.from({ length: steps + 1 }, (_, k): Point => {
      const t = k / steps;
      const [p, q, r, s] = [(1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3];
      return [(p + q) * a[0] + (r + s) * b[0], p * a[1] + q * (a[1] + bend) + r * (b[1] - bend) + s * b[1]];
    });
  });
  return { line, stretches };
}
