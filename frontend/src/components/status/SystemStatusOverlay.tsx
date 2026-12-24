import { useCallback, useEffect, useState } from "react";
import { getSystemStatus } from "../../services/api";
import type { SystemStatus } from "../../types/api";

type Check = { name: string; ok: boolean; reason: string };

function _failedChecks(status: SystemStatus): Check[] {
  const checks: Check[] = [];
  if (!status.database.ok) {
    checks.push({ name: "Database", ok: false, reason: status.database.detail ?? "Unreachable." });
  }
  if (!status.industry_model.ok) {
    checks.push({
      name: "Industry classifier",
      ok: false,
      reason: status.industry_model.detail ?? "Model artifact not found.",
    });
  }
  return checks;
}

/** Covers the app only when the database or a trained model is down, never for the optional
 * language model. If the development-only `/system/status` endpoint is missing, as in
 * production, the app shows normally. */
export function SystemStatusGate({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<SystemStatus | null | "loading">("loading");

  const check = useCallback(() => {
    setStatus("loading");
    getSystemStatus()
      .then(setStatus)
      .catch(() => setStatus(null));
  }, []);

  useEffect(() => {
    check();
  }, [check]);

  // Shown while checking too: a sleeping server would otherwise keep the page blank for a minute.
  if (status === "loading" || status === null) return <>{children}</>;

  const failed = _failedChecks(status);
  if (failed.length === 0) return <>{children}</>;

  return (
    <div
      role="alert"
      aria-live="assertive"
      className="fixed inset-0 z-50 flex items-center justify-center bg-forge-canvas/95 p-6 backdrop-blur-md"
    >
      <div className="metal-panel w-full rounded-forge-lg max-w-lg p-8">
        <p className="text-xs font-medium uppercase tracking-[0.2em] text-forge-risk">
          Service Unavailable
        </p>
        <h1 className="mt-3 font-semibold text-2xl text-forge-text">
          VentureForgeAI can't reach everything it needs.
        </h1>
        <ul className="mt-6 space-y-4">
          {failed.map((f) => (
            <li key={f.name} className="rounded-xl border border-forge-risk/20 bg-forge-risk/5 p-4">
              <p className="font-medium text-forge-risk">{f.name}</p>
              <p className="mt-1 text-sm text-forge-text-tertiary">{f.reason}</p>
            </li>
          ))}
        </ul>
        <div className="mt-6 rounded-xl border border-forge-text/10 bg-forge-text/[0.03] p-4 text-xs text-forge-text-tertiary">
          <p className="font-medium uppercase tracking-[0.1em] text-forge-text-tertiary">Development setup hint</p>
          <p className="mt-1">
            Confirm PostgreSQL is running and <code className="text-forge-text-secondary">DATABASE_URL</code> in{" "}
            <code className="text-forge-text-secondary">backend/.env</code> matches it, then run{" "}
            <code className="text-forge-text-secondary">alembic upgrade head</code> from{" "}
            <code className="text-forge-text-secondary">backend/</code>. If the model is missing, train it with{" "}
            <code className="text-forge-text-secondary">python -m ml.src.training.train_industry_classifier</code>.
            See README.md for the full setup sequence.
          </p>
        </div>
        <button
          onClick={check}
          className="mt-6 rounded-lg border border-forge-text/15 px-4 py-2.5 text-sm font-medium text-forge-text-secondary transition hover:border-forge-accent-2/50 hover:bg-forge-text/5 focus-visible:outline-none"
        >
          Retry connection
        </button>
      </div>
    </div>
  );
}
