import { useState } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import { blank } from "../execution/executionEdit";
import type { ExecutionDoc } from "../../types/execution";
import { Notice, describeError, inputClass, primaryButton, quietButton, today } from "./ui";

const QUESTIONS = [
  ["problem", "Do people have this problem?"], ["interest", "Do people want this?"], ["payment", "Will people pay for it?"],
  ["use", "Can people use it?"], ["delivery", "Can we deliver it?"],
] as const;
const VERDICTS = [["supports", "Supports the idea"], ["mixed", "Not clear"], ["against", "Goes against it"]] as const;

/** Writes down what a piece of customer work showed. Finishing a task says it was done; this
 * is what lets the venture's position move. */
export function RecordOutcome({ startupId, about, fromTask, onSaved, onClose }: { startupId: string; about: string; fromTask: string | null; onSaved: () => void; onClose: () => void }) {
  const { t } = useLanguage();
  const [tests, setTests] = useState("");
  const [learned, setLearned] = useState("");
  const [result, setResult] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      // Read again just before saving, so nobody else's change to the plan is lost.
      const current = await api.getExecution(startupId);
      const doc: ExecutionDoc = current.document ?? blank();
      const row = { ...blank("experiments", doc), hypothesis: about.slice(0, 300), status: "finished", ended_on: today(), tests, learned, result: result.trim(), from_task: fromTask };
      await api.saveExecution(startupId, { ...doc, experiments: [...doc.experiments, row] }, "Result recorded", current.saved?.version ?? 0);
      onSaved();
    } catch (e) {
      setError(describeError(e));
      setBusy(false);
    }
  };
  return (
    <form className="mt-4 space-y-4 rounded-forge-md border border-forge-accent/50 bg-forge-surface-1 p-4" onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <label className="block text-forge-1 font-medium text-forge-text">{t("What happened? Use numbers.")}
        <textarea className={`${inputClass} mt-1 min-h-[80px] font-normal`} maxLength={1000} value={result} onChange={(e) => setResult(e.target.value)} placeholder={t("Example: asked 10 people, 7 said they would use it, 2 paid.")} />
      </label>
      <label className="block text-forge-1 font-medium text-forge-text">{t("Which question does it answer?")}
        <select className={`${inputClass} mt-1 min-h-[44px] font-normal`} value={tests} onChange={(e) => setTests(e.target.value)}>
          <option value="">{t("Choose one")}</option>
          {QUESTIONS.map(([key, label]) => <option key={key} value={key}>{t(label)}</option>)}
        </select>
      </label>
      <fieldset>
        <legend className="mb-1 text-forge-1 font-medium text-forge-text">{t("What does it mean for the idea?")}</legend>
        <div className="flex flex-wrap gap-2">
          {VERDICTS.map(([key, label]) => (
            <button key={key} type="button" aria-pressed={learned === key} onClick={() => setLearned(key)} className={`min-h-[44px] rounded-forge-md border px-4 text-forge-1 ${learned === key ? "metal-gold font-semibold" : "border-forge-text/20 text-forge-text hover:border-forge-accent"}`}>{t(label)}</button>
          ))}
        </div>
      </fieldset>
      {tests === "payment" && learned === "supports" && <p className="text-forge-1 text-forge-text-secondary">{t("Choose this only if someone paid, left a deposit or signed. Saying they would pay answers “Do people want this?”.")}</p>}
      {error && <Notice tone="error">{error}</Notice>}
      <div className="flex flex-wrap gap-2">
        <button type="submit" className={primaryButton} disabled={busy || result.trim().length < 5 || !tests || !learned}>{t(busy ? "Working…" : "Save the result")}</button>
        <button type="button" className={quietButton} onClick={onClose}>{t("Cancel")}</button>
      </div>
    </form>
  );
}
