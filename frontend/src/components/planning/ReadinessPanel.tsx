import { useEffect, useState } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import { Button } from "../../primitives/Button";
import type { LevelClaim, ReadinessDoc, ReadinessLevel, ReadinessView } from "../../types/workspace";
import { EvidencePanel } from "../evidence/EvidencePanel";
import { useGuide } from "../../hooks/useGuide";
import { Field, Notice, describeError, inputClass, quietButton } from "./ui";
import { EmptyState, Loading } from "../../primitives/Workspace";

const EMPTY: LevelClaim = { met: [], note: "", links: [] };

/** A technology readiness self-assessment: the person ticks criteria and attaches evidence,
 * and the server works out the level from those and lists what is missing. */
export function ReadinessPanel({ startupId, canWrite, isOwner }: { startupId: string; canWrite: boolean; isOwner: boolean }) {
  const { t } = useLanguage();
  const [view, setView] = useState<ReadinessView | null>(null);
  const [doc, setDoc] = useState<ReadinessDoc>({ technology: "", levels: {} });
  const [open, setOpen] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [wanted, setWanted] = useState(false);
  const [allLevels, setAllLevels] = useState(false);
  const guide = useGuide(startupId);

  // A superseded request must not overwrite what the person has typed since.
  useEffect(() => {
    let current = true;
    api.getReadiness(startupId).then((v) => {
      if (!current) return;
      setView(v);
      setDoc(v.document);
    }, (e) => current && setError(describeError(e)));
    return () => { current = false; };
  }, [startupId]);
  if (!view) return error ? <Notice tone="error">{error}</Notice> : <Loading />;

  const edit = (next: ReadinessDoc) => { setDoc(next); setDirty(true); };
  const claim = (row: ReadinessLevel, change: Partial<LevelClaim>) =>
    edit({ ...doc, levels: { ...doc.levels, [row.level]: { ...EMPTY, ...doc.levels[row.level], ...change } } });
  const save = async () => {
    setBusy(true);
    setError(null);
    const levels = Object.fromEntries(Object.entries(doc.levels).map(([n, c]) => [n, { ...c, links: c.links.map((l) => l.trim()).filter(Boolean) }]));
    try {
      const saved = await api.saveReadiness(startupId, { ...doc, levels }, view.saved?.version ?? 0);
      setView(saved);
      setDoc(saved.document);
      setDirty(false);
    } catch (e) {
      setError(describeError(e));
    } finally {
      setBusy(false);
    }
  };
  // Attached files change the result but not what is being typed.
  const refresh = () => void api.getReadiness(startupId).then(setView, () => undefined);
  const { assessment } = view;
  // A shop or a service has no technology to prove, so nine levels would only be in the way.
  const fits = !guide?.workspaces.length || ["product", "software"].some((x) => guide.workspaces.includes(x));
  if (!fits && !wanted && !view.saved) {
    return (
      <section aria-labelledby="readiness-heading">
        <h2 id="readiness-heading" className="mb-4 font-semibold tracking-tight text-forge-4 text-forge-text">{t("Technology readiness")}</h2>
        <EmptyState icon="research" action={<button type="button" className={quietButton} onClick={() => setWanted(true)}>{t("Assess a technology anyway")}</button>}>
          {t("This is for a technology that still has to be proven, such as a new material or device. Your venture does not seem to depend on one.")}
        </EmptyState>
      </section>
    );
  }
  const reach = Math.max(assessment.claimed_level, assessment.supported_level) + 2;
  return (
    <section aria-labelledby="readiness-heading" className="space-y-4">
      <h2 id="readiness-heading" className="font-semibold tracking-tight text-forge-4 text-forge-text">{t("Technology readiness")}</h2>
      <div className="rounded-forge-lg metal-panel p-5" aria-live="polite">
        <ol aria-hidden="true" className="mb-3 grid grid-cols-9 gap-1">
          {assessment.levels.map((row) => (
            <li key={row.level} title={t(row.title)}
              className={`h-10 rounded-forge-sm text-center text-forge-2 font-semibold leading-10 ${row.supported ? "metal-gold" : row.claimed ? "border border-forge-accent text-forge-text" : "bg-forge-text/[.08] text-forge-text-tertiary"}`}>
              {row.level}
            </li>
          ))}
        </ol>
        <p className="text-forge-3 text-forge-text">
          {assessment.supported_level ? `${t("Supported by evidence up to level")} ${assessment.supported_level} ${t("of 9")}` : t("No level is supported by evidence yet")}
        </p>
        {assessment.claimed_level > assessment.supported_level && (
          <p className="text-forge-2 text-forge-text-secondary">{t("You ticked every criterion up to level")} {assessment.claimed_level}, {t("but evidence is missing.")}</p>
        )}
        {assessment.next && (
          <>
            <p className="mt-2 text-forge-2 text-forge-text-secondary">{t("Still needed for level")} {assessment.next.level}:</p>
            <ul className="list-disc pl-5 text-forge-2 text-forge-text-secondary">{assessment.next.missing.map((m) => <li key={m}>{t(m)}</li>)}</ul>
          </>
        )}
        <p className="mt-2 text-forge-1 text-forge-text-tertiary">{t(assessment.note)}</p>
      </div>
      <Field label={t("Technology being assessed")}>
        <input className={inputClass} value={doc.technology} maxLength={300} disabled={!canWrite} onChange={(e) => edit({ ...doc, technology: e.target.value })} />
      </Field>
      <ol className="space-y-2">
        {assessment.levels.filter((row) => allLevels || row.level <= reach).map((row) => {
          const c = { ...EMPTY, ...doc.levels[row.level] };
          return (
            <li key={row.level} className="rounded-forge-md metal-panel px-4">
              <button type="button" aria-expanded={open === row.level} onClick={() => setOpen(open === row.level ? null : row.level)}
                className="flex min-h-[44px] w-full flex-wrap items-center justify-between gap-2 py-2 text-left text-forge-2 text-forge-text">
                <span>{row.level}. {t(row.title)}</span>
                <span className="text-forge-1 text-forge-text-secondary">{row.supported ? t("supported") : row.claimed ? t("claimed, no evidence") : t("not yet")}</span>
              </button>
              {open === row.level && (
                <div className="space-y-3 pb-3">
                  {row.criteria.map((text, i) => (
                    <label key={text} className="flex min-h-[44px] items-center gap-2 text-forge-2 text-forge-text-secondary">
                      <input type="checkbox" disabled={!canWrite} checked={Boolean(c.met[i])}
                        onChange={(e) => claim(row, { met: row.criteria.map((_, k) => (k === i ? e.target.checked : Boolean(c.met[k]))) })} />
                      {t(text)}
                    </label>
                  ))}
                  <p className="text-forge-1 text-forge-text-tertiary">{t("Evidence that usually helps")}: {t(row.helpful_evidence)}</p>
                  <Field label={t("Links to evidence, one per line")}>
                    <textarea className={inputClass} rows={2} disabled={!canWrite} value={c.links.join("\n")} onChange={(e) => claim(row, { links: e.target.value.split("\n") })} />
                  </Field>
                  <Field label={t("Notes")}>
                    <textarea className={inputClass} rows={2} maxLength={1000} disabled={!canWrite} value={c.note} onChange={(e) => claim(row, { note: e.target.value })} />
                  </Field>
                  <EvidencePanel startupId={startupId} canWrite={canWrite} isOwner={isOwner} level={row.level} onChange={refresh} />
                </div>
              )}
            </li>
          );
        })}
      </ol>
      {!allLevels && assessment.levels.length > reach && <button type="button" className={quietButton} onClick={() => setAllLevels(true)}>{t("Show the later levels")}</button>}
      {error && <Notice tone="error">{error}</Notice>}
      {canWrite && dirty && <Button type="button" disabled={busy} onClick={save}>{busy ? t("Working…") : t("Save assessment")}</Button>}
      {dirty && <p role="status" className="text-forge-1 text-forge-text-secondary">{t("The result above updates when you save.")}</p>}
    </section>
  );
}
