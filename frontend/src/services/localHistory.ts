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
  confidence: number | null;
  score: number | null;
  stageLabel: string | null;
  verdict: string;
  createdAt: string;
}

/** Uses the dashboard scores the founder saw in the report, not the older funding-readiness
 * score, which can be 0 for a sound early idea. */
function overallScoreFrom(analysis: Analysis): number | null {
  const dashboard = analysis.founder_dashboard;
  if (dashboard) {
    const scores = [
      dashboard.opportunity_score,
      dashboard.budget_fit_score,
      dashboard.launch_readiness_score,
      dashboard.growth_potential_score,
    ];
    return Math.round(scores.reduce((sum, s) => sum + s, 0) / scores.length);
  }
  // Pre-founder_dashboard analysis (older stored run) — fall back to the old rubric rather than
  // showing nothing, but this is a known-lower-fidelity path, not the primary one.
  return analysis.funding_assessment?.overall_score ?? null;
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
    industry: analysis.industry_prediction?.predicted_industry ?? null,
    confidence: analysis.industry_prediction?.confidence ?? null,
    score: overallScoreFrom(analysis),
    stageLabel: analysis.business_plan?.current_stage_label ?? null,
    verdict: analysis.founder_dashboard?.verdict ?? analysis.judge_summary?.confidence_level ?? "",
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
