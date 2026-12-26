import { useLanguage } from "../../context/LanguageContext";
import { Panel, Pill, Stat } from "../../primitives/Workspace";
import type { ExecutionDoc, ExecutionSummary } from "../../types/execution";
import { shortDate, today } from "../planning/ui";

/** Progress bar whose width is a share the venture's own tasks produce; nothing is estimated. */
function Bar({ percent }: { percent: number }) {
  return (
    <span className="block h-2 rounded-full bg-forge-text/[.08]">
      <span className="block h-2 rounded-full bg-[var(--chart-1)]" style={{ width: `${percent}%` }} />
    </span>
  );
}

/** Where the plan stands: the counts, what to do next and how far each milestone is. */
export function ExecutionOverview({ doc, summary }: { doc: ExecutionDoc; summary: ExecutionSummary }) {
  const { t } = useLanguage();
  const done = doc.tasks.filter((x) => x.status === "done").length;
  const openRisks = doc.risks.filter((r) => r.status === "open" || r.status === "mitigating").length;
  return (
    <section aria-label={t("Overview")} className="space-y-4">
      <div className="flex flex-wrap gap-3">
        <Stat value={`${done}/${doc.tasks.length}`} label={t("Tasks done")} />
        <Stat value={summary.blocked.length} label={t("Blocked")} />
        <Stat value={summary.waiting.length} label={t("Waiting on other tasks")} />
        <Stat value={openRisks} label={t("Open risks")} />
      </div>
      <div className="grid items-start gap-4 text-forge-2 text-forge-text-secondary md:grid-cols-2">
        <Panel title={t("Do next")}>
          {summary.this_week.length === 0 ? <p className="text-forge-text-tertiary">{t("Nothing is due in the next seven days.")}</p> : (
            <ol className="space-y-2">
              {summary.this_week.slice(0, 5).map((x) => (
                <li key={x.id} className="flex flex-wrap items-center gap-x-2">
                  <span className="text-forge-text">{x.title}</span>
                  {x.due && <span className={x.due < today() ? "font-semibold text-forge-risk" : "text-forge-text-tertiary"}>{x.due < today() && `${t("Overdue")}: `}{shortDate(x.due)}</span>}
                  {x.priority === "high" && <Pill tone="warn">{t("high")}</Pill>}
                </li>
              ))}
            </ol>
          )}
        </Panel>
        <Panel title={t("Milestones")}>
          {summary.milestones.length === 0 ? <p className="text-forge-text-tertiary">{t("None yet.")}</p> : (
            <ul className="space-y-3">
              {summary.milestones.map((m) => (
                <li key={m.id}>
                  <p className="flex justify-between gap-2">
                    <span className="text-forge-text">{m.title}</span>
                    <span className="shrink-0 text-forge-text-tertiary">{m.due ? shortDate(m.due) : t("no date")}</span>
                  </p>
                  {m.percent !== null && <Bar percent={m.percent} />}
                  <p className="mt-1 text-forge-1 text-forge-text-tertiary">{m.percent === null ? t("no tasks yet") : `${m.done}/${m.tasks} ${t("done")}`}</p>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </section>
  );
}
