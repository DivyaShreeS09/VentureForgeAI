import { useEffect, useState } from "react";
import { getGuide } from "../services/api";
import type { VentureGuide } from "../types/api";

/** What fits this venture, from its founder's answers. Null until known, or if it cannot be read:
 * pages then show everything alike. */
export function useGuide(startupId: string | undefined): VentureGuide | null {
  const [guide, setGuide] = useState<VentureGuide | null>(null);
  useEffect(() => {
    let current = true;
    setGuide(null);
    if (!startupId) return;
    getGuide(startupId).then((g) => current && setGuide(g), () => undefined);
    return () => { current = false; };
  }, [startupId]);
  return guide;
}
