import { Emblem } from "../components/brand/Emblem";

/** Shown while a route's code loads. It is in the main bundle, so it paints at once. */
export function RouteLoadingFallback() {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex min-h-[100dvh] w-full items-center justify-center bg-forge-canvas font-forge-sans"
    >
      <div className="flex items-center gap-3">
        <Emblem className="h-16 w-16" />
        <span className="text-forge-2 text-forge-text-secondary">Loading…</span>
      </div>
    </div>
  );
}
