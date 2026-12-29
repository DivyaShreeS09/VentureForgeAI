import { useState } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import { describeError, inputClass, quietButton } from "../planning/ui";
import { Pill } from "../../primitives/Workspace";


/** Milestones and effort read from the saved screens, with the assumptions stated. */
export function BuildPlan({ startupId, canWrite }: { startupId: string; canWrite: boolean }) {
  const { t } = useLanguage();
  const [rate, setRate] = useState("");
  const [plan, setPlan] = useState<api.BuildPlan | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const hourly = Number(rate) > 0 ? Number(rate) : null;

  async function load() {
    setError(null);
    setMessage(null);
    try { setPlan(await api.getSoftwarePlan(startupId, hourly)); } catch (e) { setError(describeError(e)); }
  }
  async function propose() {
    setError(null);
    try {
      await api.proposeSoftwarePlanTasks(startupId, hourly);
      setMessage(t("Proposed. Review and approve it on the Execution page."));
    } catch (e) { setError(describeError(e)); }
  }

  // A new finance version, so the person can restore the one before it. Only done on click.
  async function addToFinance() {
    if (!plan || plan.cost === null) return;
    setError(null);
    try {
      const { document: doc, saved } = await api.getFinance(startupId);
      const line = { name: `${t("Software build")} (${plan.total_hours} h)`, amount: plan.cost, essential: true, source: "estimate" as const };
      const kept = doc.inputs.one_time_costs.filter((l) => !l.name.startsWith(t("Software build")));
      await api.saveFinance(startupId, { ...doc, inputs: { ...doc.inputs, one_time_costs: [...kept, line] } }, saved?.version ?? 0);
      setMessage(t("Added to the finance plan as a one-time estimate."));
    } catch (e) { setError(describeError(e)); }
  }

  return (
    <div className="space-y-2 pb-3">
      <label className="block text-forge-1 text-forge-text-secondary">{t("Hourly rate (₹), optional")}
        <input className={inputClass} inputMode="numeric" value={rate} onChange={(e) => setRate(e.target.value.replace(/[^\d.]/g, ""))} />
      </label>
      <button type="button" className={quietButton} onClick={load}>{t("Read the plan from this design")}</button>
      {error && <p role="alert" className="text-forge-risk">{error}</p>}
      {plan && (
        <>
          <ul className="space-y-1 text-forge-2">
            {plan.milestones.map((m) => (
              <li key={m.title} className="flex flex-wrap items-baseline justify-between gap-2">
                <span>{m.title}</span><Pill>{m.hours} h</Pill>
              </li>
            ))}
          </ul>
          <p className="text-forge-2 font-medium">
            {plan.total_hours} h{plan.cost !== null && ` · ₹${plan.cost.toLocaleString("en-IN")}`}
          </p>
          <p className="text-forge-1 text-forge-text-tertiary">{t(plan.note)}</p>
          {canWrite && <button type="button" className={quietButton} onClick={propose}>{t("Propose as execution tasks")}</button>}
          {canWrite && plan.cost !== null && <button type="button" className={quietButton} onClick={addToFinance}>{t("Add the cost to the finance plan")}</button>}
          {message && <p role="status" className="text-forge-text-secondary">{message}</p>}
        </>
      )}
    </div>
  );
}
