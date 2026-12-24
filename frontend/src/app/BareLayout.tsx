import type { ReactNode } from "react";

/** The landing and analysis-progress pages have no navigation. Route transitions are handled above
 * every layout, because an AnimatePresence inside each layout would unmount with it. */
export function BareLayout({ children }: { children: ReactNode }) {
  return <>{children}</>;
}
