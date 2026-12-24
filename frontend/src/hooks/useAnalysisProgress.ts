import { useEffect, useState } from "react";
import { analysisEventsUrl, getAnalysis } from "../services/api";
import type { Analysis } from "../types/api";

const POLL_INTERVAL_MS = 1500;
/** If no real event has arrived within this window (initial connection failed, or a reconnect
 * loop stalled), fall back to plain polling of the exact same real endpoint. Generous on purpose
 * — an EventSource reconnect attempt or a slow node shouldn't trigger a needless fallback. */
const STALE_AFTER_MS = 8_000;
/** A transient network blip on one poll tick isn't fatal (the next tick usually succeeds), but
 * consecutive failures mean something is actually wrong (backend down, disconnected) — bail out
 * to a visible recovery state rather than retrying silently forever. */
const MAX_CONSECUTIVE_POLL_FAILURES = 5;
/** Absolute ceiling on how long this hook will wait for a terminal status via any path (SSE or
 * polling) before surfacing a recovery state. A real analysis normally finishes in well under a
 * minute; this exists purely so a founder can never be left staring at an infinite spinner if
 * something upstream genuinely hangs. */
const MAX_WAIT_MS = 3 * 60_000;
const TERMINAL = new Set(["COMPLETED", "FAILED"]);

interface Result {
  analysis: Analysis | null;
  /** True once real intermediate progress has been observed at least once — lets the caller
   * distinguish "haven't heard anything yet" from "genuinely still on the very first stage". */
  connected: boolean;
  /** Set once polling has given up (too many consecutive failures) or the absolute max-wait
   * ceiling has been hit without reaching a terminal status. Never set while SSE/polling is still
   * making genuine progress. The caller should offer a retry rather than keep waiting. */
  pollError: boolean;
}

/** Act IV (The Forging) — subscribes to the real, incrementally-persisted analysis row. Prefers
 * the backend's SSE stream (a genuine push the instant a real orchestrator node completes, see
 * backend/app/api/v1/analyses.py's `stream_analysis_events`); falls back to polling
 * `GET /analyses/{id}` — the same real endpoint, just observed on a timer — only if no real event
 * arrives within `STALE_AFTER_MS`. Both paths render the exact same `Analysis` row; neither one
 * ever synthesizes progress. Stops all activity the moment a terminal status is reached. */
export function useAnalysisProgress(analysisId: string | null): Result {
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [connected, setConnected] = useState(false);
  const [pollError, setPollError] = useState(false);

  useEffect(() => {
    if (!analysisId) return;
    const id = analysisId;
    setAnalysis(null);
    setConnected(false);
    setPollError(false);

    let cancelled = false;
    let pollId: number | undefined;
    let staleTimerId: number | undefined;
    let consecutiveFailures = 0;
    const source = new EventSource(analysisEventsUrl(id), { withCredentials: true });

    function stop() {
      if (pollId !== undefined) window.clearInterval(pollId);
      if (staleTimerId !== undefined) window.clearTimeout(staleTimerId);
      if (maxWaitTimerId !== undefined) window.clearTimeout(maxWaitTimerId);
      source.close();
    }

    function giveUp() {
      if (cancelled) return;
      setPollError(true);
      stop();
    }

    function armStaleWatchdog() {
      if (staleTimerId !== undefined) window.clearTimeout(staleTimerId);
      staleTimerId = window.setTimeout(startPolling, STALE_AFTER_MS);
    }

    function startPolling() {
      if (pollId !== undefined || cancelled) return;
      pollId = window.setInterval(async () => {
        try {
          const data = await getAnalysis(id);
          if (cancelled) return;
          consecutiveFailures = 0;
          setAnalysis(data);
          setConnected(true);
          if (TERMINAL.has(data.status)) stop();
        } catch {
          // A transient poll failure isn't fatal on its own — the next tick tries again. But
          // several IN A ROW means the backend/connection is genuinely unreachable, not just a
          // one-off blip — give up rather than retry silently forever.
          consecutiveFailures += 1;
          if (consecutiveFailures >= MAX_CONSECUTIVE_POLL_FAILURES) giveUp();
        }
      }, POLL_INTERVAL_MS);
    }

    source.onmessage = (event) => {
      if (cancelled) return;
      try {
        const data = JSON.parse(event.data) as Analysis;
        setAnalysis(data);
        setConnected(true);
        armStaleWatchdog();
        if (TERMINAL.has(data.status)) stop();
      } catch {
        // Malformed event — ignore this one message rather than tearing down the connection.
      }
    };
    armStaleWatchdog();
    const maxWaitTimerId = window.setTimeout(giveUp, MAX_WAIT_MS);

    return () => {
      cancelled = true;
      stop();
    };
  }, [analysisId]);

  return { analysis, connected, pollError };
}
