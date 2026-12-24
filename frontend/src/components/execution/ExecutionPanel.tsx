import { useCallback, useEffect, useState } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import type { CollectionName, ExecutionDoc, ExecutionView, Row } from "../../types/execution";
import { describeError, downloadText, inputClass, inr, primaryButton, quietButton, toCsv } from "../planning/ui";
import { Loading, Panel } from "../../primitives/Workspace";
import { ProposalBanner } from "../design/ProposalBanner";
import { IssueList, Versions } from "../design/SidePanels";
import { ExecutionOverview } from "./ExecutionOverview";
import { ExecutionTimeline } from "./ExecutionTimeline";
import { TaskBoard } from "./TaskBoard";
import { useGuide } from "../../hooks/useGuide";
import { PITCH, SECTIONS, blank, pitchMarkdown, removeRow, setCell } from "./executionEdit";


/** Tasks, milestones, risks, actual results, experiments, legal pointers and the pitch of one
 * venture. Edits stay in the browser until saved; suggestions wait for approval. */
export function ExecutionPanel({ startupId, canWrite }: { startupId: string; canWrite: boolean }) {
  const { t } = useLanguage();
  const [view, setView] = useState<ExecutionView | null>(null);
  const [draft, setDraft] = useState<ExecutionDoc | null>(null);
  const [open, setOpen] = useState<CollectionName | "pitch">("tasks");
  const [previewing, setPreviewing] = useState(false);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const apply = useCallback((v: ExecutionView) => {
    setView(v);
    setDraft(v.document);
    setPreviewing(false);
  }, []);
  const load = useCallback(() => api.getExecution(startupId).then(apply, (e) => setError(describeError(e))), [startupId, apply]);
  useEffect(() => void load(), [load]);
  // A first plan starts from what the founder said they want; they can reword it before sending.
  const answers = useGuide(startupId)?.answers;
  const unplanned = view !== null && !view.document;
  useEffect(() => {
    if (!unplanned || !answers) return;
    const goals = answers.filter((a) => ["Priorities", "Aim", "Stage"].includes(a.topic) && a.value).map((a) => `${a.topic}: ${a.value}`);
    setText((typed) => typed || goals.join(". ").slice(0, 1000));
  }, [unplanned, answers]);

  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await work();
    } catch (e) {
      setError(describeError(e));
    } finally {
      setBusy(false);
    }
  };
  if (!view) return error ? <p role="alert" className="text-forge-risk">{error}</p> : <Loading />;

  const proposal = view.proposal?.status === "pending" ? view.proposal : null;
  const dirty = Boolean(draft && JSON.stringify(draft) !== JSON.stringify(view.document));
  const doc = previewing && proposal ? proposal.document : draft;
  const readOnly = !canWrite || previewing;
  const ask = () => run(async () => {
    await (view.document ? api.editExecution(startupId, text) : api.startExecution(startupId, text));
    setText("");
    await load();
  });
  const save = () => run(async () => {
    apply(await api.saveExecution(startupId, draft!, "Edited in the Execution page"));
    setNotice(t("Saved."));
  });
  const edit = (f: (d: ExecutionDoc) => ExecutionDoc) => !readOnly && setDraft((d) => (d ? f(d) : d));
  const s = view.summary;

  return (
    <div className="space-y-4">
      {error && <p role="alert" className="text-forge-risk">{error}</p>}
      {notice && <p role="status" className="text-forge-text-secondary">{notice}</p>}
      {proposal && (
        <ProposalBanner instruction={proposal.instruction} applied={proposal.applied} refused={proposal.refused} previewing={previewing} dirty={dirty} busy={busy} canWrite={canWrite}
          onPreview={() => setPreviewing((v) => !v)} onApprove={() => run(async () => apply(await api.approveExecutionProposal(startupId, proposal.base_version)))} onReject={() => run(async () => apply(await api.rejectExecutionProposal(startupId)))} />
      )}
      {canWrite && (
        <div className="flex flex-wrap items-end gap-2">
          <label className="min-w-[16rem] grow text-forge-1 text-forge-text-secondary">
            {view.document ? t("Ask for a change (for example: add a task to sign the lease by 2027-01-31)") : t("Describe your goals to draft a first plan, or start blank")}
            <input className={inputClass} value={text} maxLength={1000} onChange={(e) => setText(e.target.value)} />
          </label>
          <button type="button" className={quietButton} disabled={busy || text.trim().length < 3} onClick={ask}>{busy ? t("Working…") : t("Suggest")}</button>
          {!view.document && <button type="button" className={quietButton} disabled={busy} onClick={() => run(async () => apply(await api.saveExecution(startupId, blank(), "Blank plan")))}>{t("Start blank")}</button>}
        </div>
      )}
      {!doc ? (
        <p className="text-forge-2 text-forge-text-secondary">{t("No execution plan yet.")}</p>
      ) : (
        <>
          {s && !dirty && !previewing && <ExecutionOverview doc={doc} summary={s} />}
          <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
            <span role="status" className="text-forge-1 text-forge-text-tertiary">{previewing ? t("Previewing a suggestion") : dirty ? t("Unsaved changes") : view.saved ? `${t("Saved")} · v${view.saved.version}` : ""}</span>
            <div className="flex flex-wrap gap-2">
              <button type="button" className={quietButton} onClick={() => downloadText("launch-plan.csv", toCsv([
                ["Type", "Id", "Title", "Status", "Priority", "Due", "Assignee", "Milestone", "Depends on"],
                ...doc.milestones.map((m) => ["milestone", m.id, m.title, "", "", m.due, "", "", ""]),
                ...doc.tasks.map((x) => ["task", x.id, x.title, x.status, x.priority, x.due, x.assignee, x.milestone, x.depends_on]),
              ]), "text/csv")}>{t("Export roadmap (CSV)")}</button>
              {canWrite && <button type="button" className={primaryButton} disabled={busy || previewing || !dirty} onClick={save}>{t("Save")}</button>}
            </div>
          </div>
          <div role="tablist" aria-label={t("Execution sections")} className="flex gap-x-1 overflow-x-auto border-b border-forge-text/[.14]">
            {([...Object.keys(SECTIONS), "pitch"] as (CollectionName | "pitch")[]).map((k) => {
              const title = t(k === "pitch" ? "Pitch" : SECTIONS[k].title);
              const count = k === "pitch" ? 0 : doc[k].length;
              return (
                <button key={k} type="button" role="tab" aria-selected={open === k} aria-label={k === "pitch" ? title : `${title} (${count})`} onClick={() => setOpen(k)}
                  className={`flex min-h-[44px] shrink-0 items-center gap-1.5 border-b-2 px-3 text-forge-1 ${open === k ? "border-forge-accent font-semibold text-forge-text" : "border-transparent text-forge-text-secondary hover:text-forge-text"}`}>
                  {title}
                  {count > 0 && <span className="rounded-full bg-forge-text/[.1] px-1.5 tabular-nums">{count}</span>}
                </button>
              );
            })}
          </div>

          {open === "pitch" ? (
            <section aria-label={t("Pitch")} className="space-y-2">
              <p className="text-forge-1 text-forge-text-tertiary">{t("Write only what is true. Nothing here is filled in for you, and nothing is shared until you publish a summary on the Network page.")}</p>
              {PITCH.map((p) => (
                <label key={p.key} className="block text-forge-1 text-forge-text-secondary">{t(p.label)}
                  <textarea className={`${inputClass} min-h-[88px]`} readOnly={readOnly} maxLength={1000} value={doc.pitch[p.key] ?? ""} onChange={(e) => edit((d) => ({ ...d, pitch: { ...d.pitch, [p.key]: e.target.value } }))} />
                </label>
              ))}
              <button type="button" className={quietButton} onClick={() => downloadText("pitch.md", pitchMarkdown(doc.pitch), "text/markdown")}>{t("Export as Markdown")}</button>
            </section>
          ) : (
            <section aria-label={t(SECTIONS[open].title)} className="space-y-2">
              {open === "tasks" && <TaskBoard tasks={doc.tasks} readOnly={readOnly} onMove={(i, status) => edit((d) => setCell(d, "tasks", i, "status", status))} />}
              {SECTIONS[open].hint && <p className="text-forge-1 text-forge-text-tertiary">{t(SECTIONS[open].hint!)}</p>}
              {doc[open].map((row: Row, i: number) => (
                <fieldset key={String(row.id)} className="grid gap-3 rounded-forge-md metal-panel p-4 sm:grid-cols-2 lg:grid-cols-3">
                  <legend className="px-1 text-forge-1 text-forge-text-tertiary">{String(row.id)}</legend>
                  {SECTIONS[open].fields.map((f) => (
                    <label key={f.key} className={`text-forge-1 text-forge-text-secondary ${f.wide ? "sm:col-span-2 lg:col-span-3" : ""}`}>{t(f.label)}
                      {f.options ? (
                        <select className={inputClass} disabled={readOnly} value={String(row[f.key] ?? "")} onChange={(e) => edit((d) => setCell(d, open, i, f.key, e.target.value, f.kind))}>
                          {f.options.map((o) => <option key={o} value={o}>{t(o || "—")}</option>)}
                        </select>
                      ) : (
                        <input className={inputClass} readOnly={readOnly} type={f.kind === "number" ? "number" : f.kind === "date" ? "date" : "text"} value={row[f.key] === null || row[f.key] === undefined ? "" : Array.isArray(row[f.key]) ? (row[f.key] as string[]).join(", ") : String(row[f.key])}
                          onChange={(e) => edit((d) => setCell(d, open, i, f.key, e.target.value, f.kind))} />
                      )}
                    </label>
                  ))}
                  {!readOnly && <button type="button" className={quietButton} onClick={() => edit((d) => removeRow(d, open, i))}>{t("Remove")}</button>}
                </fieldset>
              ))}
              {!readOnly && <button type="button" className={quietButton} onClick={() => edit((d) => ({ ...d, [open]: [...d[open], blank(open, d)] }))}>{t("Add")} {t(SECTIONS[open].single)}</button>}
            </section>
          )}
          {s && !dirty && !previewing && (
            <section aria-label={t("Actual and planned")} className="space-y-4">
              <ExecutionTimeline doc={doc} />
              <Panel title={t("Actual results against your finance plan")}>
                {s.variance.length ? (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-forge-2 tabular-nums">
                      <thead><tr className="text-forge-1 text-forge-text-tertiary">{["Month", "Revenue", "Planned revenue", "Expenses", "Planned expenses"].map((h) => <th key={h} scope="col" className="py-1 pr-3 font-normal">{t(h)}</th>)}</tr></thead>
                      <tbody>
                        {s.variance.map((v) => (
                          <tr key={String(v.month)} className="border-t border-forge-text/[.08]">
                            <td className="py-1">{v.month}</td>
                            <td>{inr(Number(v.actual_revenue))}</td>
                            <td>{v.planned_revenue === null ? "—" : inr(Number(v.planned_revenue))}</td>
                            <td>{inr(Number(v.actual_expenses))}</td>
                            <td>{v.planned_expenses === undefined ? "—" : inr(Number(v.planned_expenses))}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : <p className="text-forge-2 text-forge-text-tertiary">{t("Add actual months above to compare them with your saved finance plan.")}</p>}
                <p className="mt-2 text-forge-1 text-forge-text-tertiary">{t("Risk order is likelihood times impact as you rated them, not a probability. Actuals are entered by you.")}</p>
              </Panel>
            </section>
          )}
          <IssueList issues={previewing && proposal ? [] : view.issues} none="No problems found in the plan." />
          <Versions versions={view.versions} current={view.saved?.version ?? 0} disabled={!canWrite || busy || dirty} onRestore={(v) => run(async () => apply(await api.restoreExecution(startupId, v)))} />
        </>
      )}
    </div>
  );
}
