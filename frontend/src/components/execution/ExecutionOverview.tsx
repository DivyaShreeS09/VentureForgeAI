import { useLanguage } from "../../context/LanguageContext";
import { Panel, Pill, Stat } from "../../primitives/Workspace";
import type { ExecutionDoc, ExecutionSummary } from "../../types/execution";

/** Progress bar whose width is a share the venture's own tasks produce; nothing is estimated. */
function Bar({ percent }: { percent: number | null }) {
  return (
    <span className="block h-2 rounded-full bg-forge-text/[.08]">
      <span className="block h-2 rounded-full bg-[var(--chart-1)]" style={{ width: `${percent ?? 0}%` }} />
    </span>
  );
}

/** Where the plan stands: counts, milestone progress, what is due soon and what is stuck. */
export function ExecutionOverview({ doc, summary }: { doc: ExecutionDoc; summary: ExecutionSummary }) {
  const { t } = useLanguage();
  const done = doc.tasks.filter((x) => x.status === "done").length;
  const percent = doc.tasks.length ? Math.round((done / doc.tasks.length) * 100) : null;
  const openRisks = doc.risks.filter((r) => r.status === "open" || r.status === "mitigating").length;
  return (
    <section aria-label={t("Overview")} className="space-y-4">
      <div className="flex flex-wrap gap-3">
        <Stat value={`${done}/${doc.tasks.length}`} label={t("Tasks done")} />
        <Stat value={summary.blocked.length} label={t("Blocked")} />
        <Stat value={summary.milestones.length} label={t("Milestones")} />
        <Stat value={openRisks} label={t("Open risks")} />
      </div>
      {percent !== null && (
        <div role="img" aria-label={`${percent}% ${t("done")}`}><Bar percent={percent} /></div>
      )}
      <p className="flex flex-wrap gap-x-4 text-forge-2 text-forge-text-tertiary empty:hidden">
        {summary.this_week.length === 0 && <span>{t("Nothing due.")}</span>}
        {summary.blocked.length === 0 && <span>{t("Nothing is blocked.")}</span>}
        {summary.milestones.length === 0 && <span>{t("Milestones")}: <span>{t("None yet.")}</span></span>}
      </p>
      <div className="grid items-start gap-4 text-forge-2 text-forge-text-secondary empty:hidden md:grid-cols-[repeat(auto-fit,minmax(18rem,1fr))]">
        {summary.milestones.length > 0 && (
          <Panel title={t("Milestones")}>
            <ul className="space-y-3">
              {summary.milestones.map((m) => (
                <li key={m.id}>
                  <p className="flex justify-between gap-2">
                    <span className="text-forge-text">{m.title}</span>
                    <span className="text-forge-text-tertiary">{m.due ?? t("no date")}</span>
                  </p>
                  <Bar percent={m.percent} />
                  <p className="mt-1 text-forge-1 text-forge-text-tertiary">
                    {m.percent === null ? t("no tasks yet") : `${m.done}/${m.tasks} ${t("done")} · ${m.percent}%`}
                  </p>
                </li>
              ))}
            </ul>
          </Panel>
        )}
        {summary.this_week.length > 0 && (
          <Panel title={t("This week")}>
            <ul className="space-y-1">
              {summary.this_week.map((x) => (
                <li key={x.id} className="flex flex-wrap items-center gap-2">
                  {x.title} {x.due && <span className="text-forge-text-tertiary">{x.due}</span>}
                  {x.priority === "high" && <Pill tone="warn">{t("high")}</Pill>}
                </li>
              ))}
            </ul>
          </Panel>
        )}
        {summary.blocked.length > 0 && (
          <Panel title={t("Blocked")}>
            <ul className="space-y-1">
              {summary.blocked.map((x) => (
                <li key={x.id}>
                  {x.title}
                  {x.waiting_on?.length ? <span className="text-forge-text-tertiary"> · {t("waiting on")} {x.waiting_on.join(", ")}</span> : null}
                </li>
              ))}
            </ul>
          </Panel>
        )}
      </div>
    </section>
  );
}
