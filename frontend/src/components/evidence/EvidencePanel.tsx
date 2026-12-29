import { useCallback, useEffect, useId, useRef, useState } from "react";
import * as api from "../../services/api";
import { useOptionalAuth } from "../../context/AuthContext";
import { useLanguage } from "../../context/LanguageContext";
import { Button } from "../../primitives/Button";
import type { EvidenceItem, EvidenceList, EvidenceRecord } from "../../types/workspace";
import { Field, Notice, describeError, inputClass } from "../planning/ui";

const RECORDS: Record<EvidenceRecord, string> = {
  venture: "The venture as a whole", finance: "Finance", procurement: "Procurement", location: "Market & location",
  research: "Research", readiness: "Technology readiness", design: "Design studio", execution: "Execution",
};
const LEVELS = [1, 2, 3, 4, 5, 6, 7, 8, 9];
const size = (bytes: number) => (bytes >= 1_000_000 ? `${(bytes / 1_000_000).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1000))} KB`);

interface Props {
  startupId: string;
  canWrite: boolean;
  isOwner: boolean;
  /** Show and add only the files of this readiness level. */
  level?: number;
  onChange?: () => void;
}

/** A venture's private files, with what each one shows, where it came from and what it supports. */
export function EvidencePanel({ startupId, canWrite, isOwner, level, onChange }: Props) {
  const { t } = useLanguage();
  const me = useOptionalAuth()?.user?.id;
  const [list, setList] = useState<EvidenceList | null>(null);
  const [tasks, setTasks] = useState<{ id: string; title: string }[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [description, setDescription] = useState("");
  const [source, setSource] = useState("");
  const [dated, setDated] = useState("");
  const [record, setRecord] = useState<EvidenceRecord>(level ? "readiness" : "venture");
  const [ref, setRef] = useState(level ? String(level) : "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const picker = useRef<HTMLInputElement>(null);
  const heading = useId();

  const load = useCallback(async () => {
    try {
      setList(await api.listEvidence(startupId));
    } catch (e) {
      setError(describeError(e));
    }
  }, [startupId]);
  useEffect(() => {
    void load();
    if (!level) void api.getExecution(startupId).then((v) => setTasks((v.document?.tasks ?? []).map((x) => ({ id: String(x.id), title: String(x.title) }))), () => undefined);
  }, [load, level, startupId]);

  const run = async (work: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await work();
      onChange?.();
    } catch (e) {
      setError(describeError(e));
    } finally {
      await load();
      setBusy(false);
    }
  };
  const add = () => run(async () => {
    const item = await api.uploadEvidence(startupId, file!);
    await api.describeEvidence(startupId, item.id, { description, source, dated: dated || null, record, record_ref: ref });
    setFile(null);
    setDescription("");
    setSource("");
    setDated("");
    if (picker.current) picker.current.value = "";
  });
  const choose = (next: EvidenceRecord) => {
    setRecord(next);
    setRef(next === "readiness" ? "1" : "");
  };
  const supports = (item: EvidenceItem) => {
    if (item.record === "readiness") return `${t("Technology readiness")}, ${t("level")} ${item.record_ref}`;
    const task = tasks.find((x) => x.id === item.record_ref);
    return t(RECORDS[item.record]) + (task ? `: ${task.title}` : "");
  };

  const items = list?.items.filter((i) => !level || (i.record === "readiness" && i.record_ref === String(level)));
  return (
    <section aria-labelledby={heading} className="space-y-4">
      <h2 id={heading} className={level ? "text-forge-2 text-forge-text" : "font-semibold tracking-tight text-forge-4 text-forge-text"}>
        {level ? `${t("Evidence for level")} ${level}` : t("Evidence")}
      </h2>
      {!level && <p className="text-forge-1 text-forge-text-tertiary">{t("Files stay private to this venture and the people you share it with. Nobody has checked what they claim.")}</p>}
      {error && <Notice tone="error">{error}</Notice>}
      {items?.length === 0 && <p className="text-forge-2 text-forge-text-tertiary">{t(level ? "No evidence has been added yet." : "Nothing is attached yet. Useful files are supplier quotes, notes from customer talks, survey results and test reports.")}</p>}
      <ul className="space-y-2" aria-label={t("Evidence files")}>
        {items?.map((i) => (
          <li key={i.id} className="flex flex-wrap items-start justify-between gap-2 rounded-forge-md metal-panel p-3 text-forge-1 text-forge-text-secondary">
            <span aria-hidden="true" className="flex h-10 w-12 shrink-0 items-center justify-center rounded-forge-sm bg-forge-accent/15 text-forge-1 font-medium uppercase text-forge-accent">
              {i.filename.includes(".") ? i.filename.split(".").pop()?.slice(0, 4) : "file"}
            </span>
            <div className="min-w-0 flex-1">
              <p className="break-all text-forge-2 text-forge-text">{i.filename} <span className="text-forge-1 text-forge-text-tertiary">{size(i.size)}</span></p>
              <p>{i.description || t("No description")}</p>
              <p className="text-forge-text-tertiary">
                {[supports(i), i.source && `${t("from")} ${i.source}`, i.dated && `${t("dated")} ${i.dated}`, i.uploaded_by && `${t("added by")} ${i.uploaded_by}`].filter(Boolean).join(" · ")}
              </p>
            </div>
            <div className="flex gap-3">
              <a className="min-h-[44px] py-2 underline underline-offset-4 text-forge-text" href={api.evidenceFileUrl(startupId, i.id)} aria-label={`${t("Download")} ${i.filename}`}>{t("Download")}</a>
              {canWrite && (isOwner || i.uploaded_by_id === me) && (
                <button type="button" className="min-h-[44px] underline underline-offset-4" disabled={busy} aria-label={`${t("Delete")} ${i.filename}`}
                  onClick={() => { if (window.confirm(t("Delete this file for everyone? This cannot be undone."))) void run(() => api.deleteEvidence(startupId, i.id)); }}>{t("Delete")}</button>
              )}
            </div>
          </li>
        ))}
      </ul>
      {canWrite && (
        <form className={`grid gap-4 sm:grid-cols-2 ${level ? "" : "rounded-forge-lg metal-panel p-5"}`} onSubmit={(e) => { e.preventDefault(); void add(); }}>
          <Field label={t("File")} hint={list ? `${list.accepted}; ${t("up to")} ${size(list.max_bytes)}` : undefined}>
            <input ref={picker} type="file" className={inputClass} accept=".pdf,.png,.jpg,.jpeg,.webp,.docx,.xlsx,.txt,.md,.csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </Field>
          <Field label={t("What it shows")}>
            <input className={inputClass} value={description} maxLength={500} onChange={(e) => setDescription(e.target.value)} />
          </Field>
          <Field label={t("Where it came from")}>
            <input className={inputClass} value={source} maxLength={300} onChange={(e) => setSource(e.target.value)} />
          </Field>
          <Field label={t("Date on the document")}>
            <input type="date" className={inputClass} value={dated} onChange={(e) => setDated(e.target.value)} />
          </Field>
          {!level && (
            <Field label={t("What it supports")}>
              <select className={inputClass} value={record} onChange={(e) => choose(e.target.value as EvidenceRecord)}>
                {Object.entries(RECORDS).map(([id, name]) => <option key={id} value={id}>{t(name)}</option>)}
              </select>
            </Field>
          )}
          {!level && record === "readiness" && (
            <Field label={t("Readiness level")}>
              <select className={inputClass} value={ref} onChange={(e) => setRef(e.target.value)}>{LEVELS.map((n) => <option key={n}>{n}</option>)}</select>
            </Field>
          )}
          {!level && record === "execution" && tasks.length > 0 && (
            <Field label={t("Task")}>
              <select className={inputClass} value={ref} onChange={(e) => setRef(e.target.value)}>
                <option value="">{t("No particular task")}</option>
                {tasks.map((x) => <option key={x.id} value={x.id}>{x.title}</option>)}
              </select>
            </Field>
          )}
          <div className="sm:col-span-2"><Button type="submit" disabled={busy || !file}>{busy ? t("Working…") : t("Add evidence")}</Button></div>
        </form>
      )}
    </section>
  );
}
