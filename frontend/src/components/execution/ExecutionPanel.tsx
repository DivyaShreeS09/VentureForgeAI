import { useCallback, useEffect, useState } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import type { Position } from "../../types/planning";
import type { ExecutionDoc, ExecutionView, Row } from "../../types/execution";
import { describeError, downloadText, inputClass, inr, primaryButton, quietButton, toCsv } from "../planning/ui";
import { Loading, Panel } from "../../primitives/Workspace";
import { ProposalBanner } from "../design/ProposalBanner";
import { IssueList, Versions } from "../design/SidePanels";
import { ExecutionOverview } from "./ExecutionOverview";
import { ExecutionTimeline } from "./ExecutionTimeline";
import { TaskBoard } from "./TaskBoard";
import { Roadmap, stagesOf } from "../planning/Roadmap";
import { useGuide } from "../../hooks/useGuide";
import { Records } from "./Records";
import { GROUPS, PITCH, blank, pitchMarkdown } from "./executionEdit";


/** The title behind an id, for people reading the exported file. */
const named = (rows: Row[], id: Row[string]) => String(rows.find((r) => r.id === id)?.title ?? "");

/** Tasks, milestones, risks, actual results, experiments, legal pointers and the pitch of one
 * venture. Edits stay in the browser until saved; suggestions wait for approval. */
export function ExecutionPanel({ startupId, canWrite }: { startupId: string; canWrite: boolean }) {
  const { t } = useLanguage();
  const [view, setView] = useState<ExecutionView | null>(null);
  const [draft, setDraft] = useState<ExecutionDoc | null>(null);
  const [open, setOpen] = useState("plan");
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
  // A recorded test result makes a document, but not yet a plan.
  const unplanned = view !== null && !view.document?.tasks.length && !view.document?.milestones.length;
  const [next, setNext] = useState<Position["next"] | null>(null);
  useEffect(() => {
    let current = true;
    if (unplanned) api.getCheckup(startupId).then(({ position }) => current && setNext(position?.next ?? null), () => undefined);
    return () => { current = false; };
  }, [startupId, unplanned]);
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
    await (unplanned ? api.startExecution(startupId, text) : api.editExecution(startupId, text));
    setText("");
    await load();
  });
  const save = () => run(async () => {
    apply(await api.saveExecution(startupId, draft!, "Edited in the launch plan", view.saved?.version ?? 0));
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
            {!unplanned ? t("Ask for a change (for example: add a task to sign the lease by 2027-01-31)") : t("Describe your goals to draft a first plan, or start blank")}
            <input className={inputClass} value={text} maxLength={1000} onChange={(e) => setText(e.target.value)} />
          </label>
          <button type="button" className={quietButton} disabled={busy || text.trim().length < 3} onClick={ask}>{busy ? t("Working…") : t("Suggest")}</button>
          {!view.document && <button type="button" className={quietButton} disabled={busy} onClick={() => run(async () => apply(await api.saveExecution(startupId, blank(), "Blank plan", 0)))}>{t("Start blank")}</button>}
        </div>
      )}
      {unplanned && next && !draft?.tasks.length && !previewing && (
        <Panel title={t("Start with one task")}>
          <p className="font-semibold text-forge-text">{t(next.title)}</p>
          <p className="mt-1 text-forge-2 text-forge-text-secondary">{t(next.why)}</p>
          {canWrite && (
            <button type="button" className={`${primaryButton} mt-3`} onClick={() => setDraft((d) => {
              const plan = d ?? blank();
              return { ...plan, tasks: [{ ...blank("tasks", plan), title: next.title, detail: next.done_when }] };
            })}>{t("Add it to the plan")}</button>
          )}
        </Panel>
      )}
      {!doc ? (
        <p className="text-forge-2 text-forge-text-secondary">{t("No launch plan yet. Describe your goals above, and a first plan is drafted for you to review.")}</p>
      ) : (
        <>
          <div role="tablist" aria-label={t("Launch plan sections")} className="flex gap-x-1 overflow-x-auto border-b border-forge-text/[.14]">
            {GROUPS.map((g) => (
              <button key={g.id} type="button" role="tab" aria-selected={open === g.id} onClick={() => setOpen(g.id)}
                className={`min-h-[44px] shrink-0 border-b-2 px-3 text-forge-2 ${open === g.id ? "border-forge-accent font-semibold text-forge-text" : "border-transparent text-forge-text-secondary hover:text-forge-text"}`}>
                {t(g.title)}
              </button>
            ))}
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
          ) : open === "plan" ? (
            <div className="space-y-6">
              {/* The counts describe the saved plan, so they hold still while a draft is being edited. */}
              {s && view.document && !unplanned && !previewing && <ExecutionOverview doc={view.document} summary={s} />}
              <TaskBoard doc={doc} readOnly={readOnly} edit={edit} />
              {doc.milestones.length > 0 && <Panel title={t("Roadmap")}><Roadmap stages={stagesOf(doc)} /></Panel>}
              <ExecutionTimeline doc={doc} />
              <details>
                <summary className="min-h-[44px] cursor-pointer py-3 text-forge-2 text-forge-text">{t("Add or change milestones")}</summary>
                <Records doc={doc} name="milestones" readOnly={readOnly} edit={edit} />
              </details>
              <IssueList issues={previewing || dirty ? [] : view.issues} none={previewing || dirty ? "The plan is checked again when you save." : "No problems found in the plan."} />
            </div>
          ) : (
            <div className="space-y-6">
              {GROUPS.find((g) => g.id === open)!.holds.map((name) => <Records key={name} doc={doc} name={name} readOnly={readOnly} edit={edit} />)}
            </div>
          )}
          {open === "results" && s && !dirty && !previewing && (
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
                <p className="mt-2 text-forge-1 text-forge-text-tertiary">{t("Actual results are entered by you; planned figures come from your saved finance plan.")}</p>
              </Panel>
          )}
          <div className={`flex flex-wrap items-center justify-between gap-2 ${dirty ? "sticky bottom-20 z-10 rounded-forge-md metal-panel px-4 py-2 shadow-forge-1 lg:bottom-4" : ""}`}>
            <span role="status" className="text-forge-1 text-forge-text-tertiary">{previewing ? t("Previewing a suggestion") : dirty ? t("Unsaved changes") : view.saved ? `${t("Saved")} · v${view.saved.version}` : ""}</span>
            <div className="flex flex-wrap gap-2">
              <button type="button" className={quietButton} onClick={() => downloadText("launch-plan.csv", toCsv([
                ["Type", "Title", "Status", "Priority", "Due", "Assignee", "Milestone", "Must be finished first"],
                ...doc.milestones.map((m) => ["milestone", m.title, "", "", m.due, "", "", ""]),
                ...doc.tasks.map((x) => ["task", x.title, x.status, x.priority, x.due, x.assignee, named(doc.milestones, x.milestone), ((x.depends_on as string[] | null) ?? []).map((d) => named(doc.tasks, d)).join("; ")]),
              ]), "text/csv")}>{t("Export roadmap (CSV)")}</button>
              {canWrite && <button type="button" className={primaryButton} disabled={busy || previewing || !dirty} onClick={save}>{t("Save")}</button>}
            </div>
          </div>
          <details>
            <summary className="min-h-[44px] cursor-pointer py-3 text-forge-2 text-forge-text">{t("Saved versions")}</summary>
            <Versions versions={view.versions} current={view.saved?.version ?? 0} disabled={!canWrite || busy || dirty} onRestore={(v) => run(async () => apply(await api.restoreExecution(startupId, v)))} />
          </details>
        </>
      )}
    </div>
  );
}
