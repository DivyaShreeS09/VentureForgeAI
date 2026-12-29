import { useLanguage } from "../../context/LanguageContext";
import type { ExecutionDoc } from "../../types/execution";
import type { RoadmapStage } from "../../types/planning";
import { shortDate } from "./ui";

const STATUS: Record<string, [string, string]> = {
  todo: ["To do", "border-forge-text/30"],
  doing: ["Doing", "border-forge-accent"],
  blocked: ["Blocked", "border-forge-risk"],
  done: ["Done", "border-forge-confirmed"],
};
const RANK: Record<string, number> = { high: 0, medium: 1, low: 2 };

/** The same stages the server builds for the Blueprint, from a plan being edited. */
export function stagesOf(doc: ExecutionDoc): RoadmapStage[] {
  const titles = new Map(doc.tasks.map((x) => [String(x.id), String(x.title)]));
  const text = (v: unknown) => (typeof v === "string" ? v : "");
  const byDate = (a: { due: string }, b: { due: string }) => (a.due || "9999").localeCompare(b.due || "9999");
  const tasks = (milestone: string) =>
    doc.tasks
      .filter((x) => text(x.milestone) === milestone)
      .map((x) => ({ title: text(x.title), priority: text(x.priority) || "medium", status: text(x.status) || "todo", due: text(x.due), after: (Array.isArray(x.depends_on) ? x.depends_on : []).flatMap((d) => titles.get(String(d)) ?? []) }))
      .sort((a, b) => byDate(a, b) || RANK[a.priority] - RANK[b.priority]);
  const stages = doc.milestones.map((m) => ({ title: text(m.title), due: text(m.due), tasks: tasks(String(m.id)) })).sort(byDate);
  const loose = tasks("");
  return loose.length ? [...stages, { title: "", due: "", tasks: loose }] : stages;
}

/** Milestones in order, each with its tasks: what comes first, what is urgent and what waits. */
export function Roadmap({ stages }: { stages: RoadmapStage[] }) {
  const { t } = useLanguage();
  if (!stages.length) return null;
  return (
    <ol aria-label={t("Roadmap")} className="relative space-y-6 border-l-2 border-forge-accent/40 pl-5">
      {stages.map((stage, i) => {
        const done = stage.tasks.filter((x) => x.status === "done").length;
        return (
          <li key={i} className="relative print:break-inside-avoid">
            <span aria-hidden="true" className="absolute -left-[1.85rem] top-0.5 flex h-5 w-5 items-center justify-center rounded-full border border-forge-accent bg-forge-canvas text-[11px] font-bold text-forge-accent">{i + 1}</span>
            <p className="text-forge-2 font-semibold text-forge-text">
              {stage.title || t("Not in a milestone")}
              <span className="ml-2 font-normal text-forge-text-tertiary">{stage.due && `${shortDate(stage.due)} · `}{done}/{stage.tasks.length} {t("tasks done")}</span>
            </p>
            <ul className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {stage.tasks.map((task, j) => {
                const [label, edge] = STATUS[task.status] ?? STATUS.todo;
                return (
                  <li key={j} className={`rounded-forge-md border-l-4 bg-forge-text/[.04] px-3 py-2 ${edge}`}>
                    <p className={`text-forge-2 text-forge-text ${task.status === "done" ? "line-through opacity-70" : ""}`}>{task.title}</p>
                    <p className="text-forge-1 text-forge-text-secondary">
                      {[t(label), task.due && shortDate(task.due)].filter(Boolean).join(" · ")}
                      {task.priority === "high" && task.status !== "done" && <strong className="text-forge-risk"> · {t("High priority")}</strong>}
                    </p>
                    {task.after.length > 0 && task.status !== "done" && <p className="text-forge-1 text-forge-text-tertiary">{t("After")}: {task.after.join(", ")}</p>}
                  </li>
                );
              })}
            </ul>
          </li>
        );
      })}
    </ol>
  );
}
