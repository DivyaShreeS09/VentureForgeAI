import { useIsDark } from "../../theme/ThemeProvider";
import { LightTrails } from "./LightTrails";
import { mediaUrl } from "./media";

const COVERS = 4;

/** An abstract cover chosen by the venture's id, so a venture always keeps the same one. It is
 * decoration, not a picture of the business. Supplied art (cover-1 to cover-4) replaces the
 * painted metal. */
export function VentureCover({ id, name, className = "" }: { id: string; name: string; className?: string }) {
  const seed = [...id].reduce((n, ch) => (n * 31 + ch.charCodeAt(0)) >>> 0, 7);
  const art = mediaUrl(`cover-${(seed % COVERS) + 1}`, useIsDark());
  return (
    <div aria-hidden="true" className={`relative isolate overflow-hidden border border-forge-surface-border bg-forge-surface-1 ${className}`}>
      {art ? <img src={art} alt="" loading="lazy" className="absolute inset-0 h-full w-full object-cover" /> : (
        <div className="absolute inset-0" style={{ transform: `scale(${seed % 2 ? -1.2 : 1.2}, ${seed % 3 ? 1.2 : -1.2})` }}><LightTrails variant="cover" /></div>
      )}
      {!art && <span className="metal-title absolute bottom-2 left-5 text-[72px] font-bold leading-none">{name.trim().charAt(0).toUpperCase()}</span>}
    </div>
  );
}
