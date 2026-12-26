import { useEffect, useRef, useState } from "react";
import { useLanguage } from "../../context/LanguageContext";
import type { ExecutionDoc, Row } from "../../types/execution";
import { quietButton, shortDate, today } from "../planning/ui";
import { RecordForm } from "./Records";
import { STATUS_LABEL, blank, setCell } from "./executionEdit";

const COLUMNS = ["todo", "doing", "blocked", "done"] as const;
const PRIORITY: Record<string, { dot: string; rank: number }> = {
  high: { dot: "bg-forge-risk", rank: 0 }, medium: { dot: "bg-forge-notsure", rank: 1 }, low: { dot: "bg-forge-confirmed", rank: 2 },
};
const rank = (x: Row) => PRIORITY[String(x.priority)]?.rank ?? 1;
/** Earliest due first, then priority: the same order the server uses for "do next". */
const byUrgency = (a: Row, b: Row) => String(a.due ?? "9999").localeCompare(String(b.due ?? "9999")) || rank(a) - rank(b);

/** Tasks grouped by status, most urgent first. A card opens its details under the board. */
export function TaskBoard({ doc, readOnly, edit }: { doc: ExecutionDoc; readOnly: boolean; edit: (change: (doc: ExecutionDoc) => ExecutionDoc) => void }) {
  const { t } = useLanguage();
  const [open, setOpen] = useState<string | null>(null);
  const editor = useRef<HTMLDivElement>(null);
  const openIndex = doc.tasks.findIndex((x) => x.id === open);
  useEffect(() => { if (open) editor.current?.focus(); }, [open]);
  const byId = new Map(doc.tasks.map((x) => [x.id, x]));
  const add = () => {
    const row = blank("tasks", doc);
    edit((d) => ({ ...d, tasks: [...d.tasks, row] }));
    setOpen(String(row.id));
  };
  return (
    <section aria-label={t("Tasks")} className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-forge-3 font-semibold text-forge-text">{t("Tasks")}</h3>
        {!readOnly && <button type="button" className={quietButton} onClick={add}>{t("Add")} {t("task")}</button>}
      </div>
      <div className="grid items-start gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {COLUMNS.map((status, column) => {
          const cards = doc.tasks.map((task, index) => ({ task, index })).filter(({ task }) => task.status === status).sort((a, b) => byUrgency(a.task, b.task));
          return (
            <section key={status} aria-label={t(STATUS_LABEL[status])} className="rounded-forge-md border border-forge-text/[.12] bg-forge-text/[.02] p-2">
              <h4 className="mb-2 flex justify-between px-1 text-forge-1 font-semibold text-forge-text">
                {t(STATUS_LABEL[status])} <span className="text-forge-text-tertiary">{cards.length}</span>
              </h4>
              <ul className="space-y-2">
                {cards.map(({ task, index }) => {
                  const overdue = status !== "done" && typeof task.due === "string" && task.due < today();
                  const waits = status === "done" ? [] : ((task.depends_on as string[] | null) ?? []).map((d) => byId.get(d)).filter((d): d is Row => !!d && d.status !== "done");
                  return (
                    <li key={String(task.id)} className={`rounded-forge-sm metal-panel text-forge-1 ${open === task.id ? "outline outline-2 outline-forge-accent" : ""}`}>
                      <button type="button" aria-expanded={open === task.id} onClick={() => setOpen(open === task.id ? null : String(task.id))} className="block w-full p-2.5 text-left">
                        <span className="flex items-start gap-2 text-forge-text">
                          <span aria-hidden="true" className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${PRIORITY[String(task.priority)]?.dot ?? ""}`} />
                          <span>{String(task.title)}<span className="sr-only"> ({t(String(task.priority))})</span></span>
                        </span>
                        <span className="mt-1 block pl-4 text-forge-text-tertiary empty:hidden">
                          {task.due && <span className={overdue ? "font-semibold text-forge-risk" : ""}>{overdue && `${t("Overdue")}: `}{shortDate(String(task.due))}</span>}
                          {task.due && task.assignee ? " · " : ""}{task.assignee}
                        </span>
                        {waits.length > 0 && <span className="mt-1 block pl-4 text-forge-notsure">{t("Waiting for")}: {waits.map((w) => String(w.title)).join(", ")}</span>}
                      </button>
                      {!readOnly && (
                        <div className="flex justify-between px-1">
                          <button type="button" disabled={column === 0} aria-label={`${t("Move earlier")}: ${task.title}`} className="min-h-[32px] px-2 disabled:invisible" onClick={() => edit((d) => setCell(d, "tasks", index, "status", COLUMNS[column - 1]))}>←</button>
                          <button type="button" disabled={column === COLUMNS.length - 1} aria-label={`${t("Move later")}: ${task.title}`} className="min-h-[32px] px-2 disabled:invisible" onClick={() => edit((d) => setCell(d, "tasks", index, "status", COLUMNS[column + 1]))}>→</button>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>
          );
        })}
      </div>
      {openIndex >= 0 && (
        <div ref={editor} tabIndex={-1} role="group" aria-label={`${t("Task")}: ${doc.tasks[openIndex].title}`} className="scroll-mt-24 rounded-forge-md metal-panel p-4 focus:outline-none">
          <RecordForm doc={doc} name="tasks" readOnly={readOnly} edit={edit} index={openIndex} onClose={() => setOpen(null)} />
        </div>
      )}
    </section>
  );
}
