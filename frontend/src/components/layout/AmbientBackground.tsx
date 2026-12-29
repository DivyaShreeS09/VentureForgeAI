import { LightTrails } from "../brand/LightTrails";

/** Fixed star positions (percent of the screen) and sizes; the first few twinkle. */
const STARS: [number, number, number][] = [
  [8, 18, 3], [23, 7, 2], [47, 12, 3], [71, 22, 2], [92, 34, 3], [15, 62, 2], [64, 78, 2], [86, 68, 3],
  [4, 40, 1], [12, 86, 1], [19, 33, 1], [28, 51, 1], [33, 21, 1], [38, 90, 1], [42, 66, 1], [51, 37, 1],
  [55, 88, 1], [59, 5, 1], [67, 49, 1], [74, 92, 1], [78, 8, 1], [81, 45, 1], [89, 12, 1], [96, 82, 1],
];
const TWINKLING = 8;

export function Stars() {
  return STARS.map(([x, y, size], i) => (
    <span
      key={`${x}-${y}`}
      aria-hidden="true"
      className={`absolute rounded-full ${i < TWINKLING ? "twinkle" : ""}`}
      style={{ left: `${x}%`, top: `${y}%`, width: size, height: size, background: "var(--sky-star)", animationDelay: `${i * -0.9}s` }}
    />
  ));
}

/** The backdrop of every screen: the theme's sky, a few stars and light trails in the corners,
 * where they stay clear of the content. */
export function AmbientBackground() {
  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10 overflow-hidden print:hidden">
      <div className="forge-nebula absolute inset-0" />
      <Stars />
      <LightTrails variant="corner" className="absolute inset-0 opacity-70" />
    </div>
  );
}
