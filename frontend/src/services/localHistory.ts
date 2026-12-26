import type { Analysis } from "../types/api";
import { scopedKey } from "./storageScope";

/** Browser-local analysis history, kept per signed-in account (see storageScope.ts).
 * Distinct from the backend's own Postgres persistence (which just backs `GET /analyses/{id}`
 * for reload-safety); this is purely a client-side convenience list of past runs on this device. */
export interface HistoryEntry {
  analysisId: string;
  startupId: string;
  name: string;
  industry: string | null;
  stageLabel: string | null;
  createdAt: string;
}

const STORAGE_BASE = "ventureforge.history.v1";
const storageKey = () => scopedKey(STORAGE_BASE);

function readAll(): HistoryEntry[] {
  try {
    const raw = window.localStorage.getItem(storageKey());
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function writeAll(entries: HistoryEntry[]): void {
  try {
    window.localStorage.setItem(storageKey(), JSON.stringify(entries));
  } catch {
    // Storage unavailable (private browsing quota, etc.) — history simply won't persist.
  }
}

export function listHistory(): HistoryEntry[] {
  return readAll().sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime());
}

export function recordAnalysis(startupName: string, analysis: Analysis): void {
  const entries = readAll().filter((e) => e.analysisId !== analysis.id);
  entries.push({
    analysisId: analysis.id,
    startupId: analysis.startup_id,
    name: startupName,
    industry: analysis.business_plan?.business_type_label ?? analysis.industry_prediction?.predicted_industry ?? null,
    stageLabel: analysis.business_plan?.current_stage_label ?? null,
    createdAt: analysis.created_at,
  });
  writeAll(entries);
}

export function deleteHistoryEntry(analysisId: string): void {
  writeAll(readAll().filter((e) => e.analysisId !== analysisId));
}

export function clearHistory(): void {
  writeAll([]);
}

export function exportHistoryAsJson(): string {
  return JSON.stringify(listHistory(), null, 2);
}
