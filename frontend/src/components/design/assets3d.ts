import { useSyncExternalStore } from "react";

/** Which realistic models are installed, and which have failed to load. Everything falls back
 * to the simple built-in shapes, so the studio works with none of them. */

interface ManifestFile {
  kind: string;
  id: string;
  file: string;
}

let models = new Map<string, string>();
let loaded = false;
const failed = new Set<string>();
const listeners = new Set<() => void>();
let version = 0;

const changed = () => {
  version += 1;
  listeners.forEach((l) => l());
};

export async function loadManifest(fetcher: typeof fetch = fetch): Promise<void> {
  if (loaded) return;
  loaded = true;
  try {
    const response = await fetcher(`${import.meta.env.BASE_URL}assets3d/manifest.json`);
    if (!response.ok) return;
    const data = (await response.json()) as { files?: ManifestFile[] };
    models = new Map(
      (data.files ?? []).filter((f) => f.kind === "model").map((f) => [f.id, `${import.meta.env.BASE_URL}assets3d/${f.file}`]),
    );
  } catch {
    models = new Map();
  } finally {
    changed();
  }
}

export function reportFailure(asset: string): void {
  if (!failed.has(asset)) {
    failed.add(asset);
    changed();
  }
}

/** The model file for an asset, or null if it has none or it could not be loaded. */
export function modelUrl(asset: string): string | null {
  return failed.has(asset) ? null : (models.get(asset) ?? null);
}

export function usePrefetchAssets() {
  void loadManifest();
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => version,
  );
}

export const failedAssets = (): string[] => [...failed];
