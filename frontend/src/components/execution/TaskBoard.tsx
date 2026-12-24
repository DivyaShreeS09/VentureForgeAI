import { useLanguage } from "../../context/LanguageContext";
import type { Row } from "../../types/execution";

const COLUMNS = ["todo", "doing", "blocked", "done"] as const;
const PRIORITY_DOT: Record<string, string> = { high: "bg-forge-risk", medium: "bg-forge-notsure", low: "bg-forge-confirmed" };

/** Tasks grouped by status. Moving a card changes its status in the draft; the form list under
 * the board stays the place for every other field. */
export function TaskBoard({ tasks, readOnly, onMove }: { tasks: Row[]; readOnly: boolean; onMove: (index: number, status: string) => void }) {
  const { t } = useLanguage();
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {COLUMNS.map((status, column) => {
        const cards = tasks.map((task, index) => ({ task, index })).filter(({ task }) => task.status === status);
        return (
          <section key={status} aria-label={t(status)} className="rounded-forge-md border border-forge-text/[.12] bg-forge-text/[.02] p-2">
            <h3 className="mb-2 flex justify-between text-forge-1 font-semibold capitalize text-forge-text">
              {t(status)} <span className="text-forge-text-tertiary">{cards.length}</span>
            </h3>
            <ul className="space-y-2">
              {cards.map(({ task, index }) => (
                <li key={String(task.id)} className="rounded-forge-sm metal-panel p-2 text-forge-1">
                  <p className="flex items-start gap-2 text-forge-text">
                    <span aria-hidden="true" className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${PRIORITY_DOT[String(task.priority)] ?? ""}`} />
                    {String(task.title)}
                  </p>
                  <p className="mt-1 text-forge-text-tertiary">
                    {[task.assignee, task.due].filter(Boolean).join(" · ") || " "}
                  </p>
                  {!readOnly && (
                    <div className="mt-1 flex justify-between">
                      <button type="button" disabled={column === 0} aria-label={`${t("Move earlier")}: ${task.title}`} className="min-h-[32px] px-2 disabled:opacity-30" onClick={() => onMove(index, COLUMNS[column - 1])}>←</button>
                      <button type="button" disabled={column === COLUMNS.length - 1} aria-label={`${t("Move later")}: ${task.title}`} className="min-h-[32px] px-2 disabled:opacity-30" onClick={() => onMove(index, COLUMNS[column + 1])}>→</button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
