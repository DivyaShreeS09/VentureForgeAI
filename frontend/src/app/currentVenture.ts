import { useMemo, useSyncExternalStore } from "react";
import { scopedKey } from "../services/storageScope";

/** The venture last opened, so the navigation can offer its workspaces from any page. */
export interface CurrentVenture { id: string; name: string }

const KEY = "ventureforge-current-venture";
const listeners = new Set<() => void>();

const read = () => {
  try {
    return localStorage.getItem(scopedKey(KEY));
  } catch {
    return null;
  }
};

export function setCurrentVenture(venture: CurrentVenture | null) {
  try {
    if (venture) localStorage.setItem(scopedKey(KEY), JSON.stringify({ id: venture.id, name: venture.name }));
    else localStorage.removeItem(scopedKey(KEY));
  } catch {
    // Storage is blocked: the navigation then shows no venture section outside a venture.
  }
  listeners.forEach((tell) => tell());
}

export function useCurrentVenture(): CurrentVenture | null {
  const saved = useSyncExternalStore((tell) => {
    listeners.add(tell);
    return () => listeners.delete(tell);
  }, read);
  return useMemo(() => {
    try {
      const value = JSON.parse(saved ?? "null") as CurrentVenture | null;
      return value?.id && value.name ? value : null;
    } catch {
      return null;
    }
  }, [saved]);
}
