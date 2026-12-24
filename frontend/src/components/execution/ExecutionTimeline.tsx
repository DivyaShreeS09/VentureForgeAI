import { useLanguage } from "../../context/LanguageContext";
import { EmptyState, Panel } from "../../primitives/Workspace";
import type { ExecutionDoc, Row } from "../../types/execution";

const DOT: Record<string, string> = { todo: "bg-forge-text/40", doing: "bg-forge-accent", blocked: "bg-forge-risk", done: "bg-forge-confirmed" };
const day = (iso: unknown) => (typeof iso === "string" && iso ? Date.parse(iso) : NaN);

/** Milestones and tasks on one date axis, plus which tasks wait on unfinished work.
 * Everything comes from the saved plan's own dates and dependencies; nothing is scheduled for you. */
export function ExecutionTimeline({ doc }: { doc: ExecutionDoc }) {
  const { t } = useLanguage();
  const dated = [...doc.milestones, ...doc.tasks].map((r) => day(r.due)).filter((d) => !Number.isNaN(d));
  if (!dated.length) {
    return <Panel title={t("Timeline")}><EmptyState>{t("Give milestones and tasks a due date to see them on a timeline.")}</EmptyState></Panel>;
  }
  const first = Math.min(...dated);
  const span = Math.max(Math.max(...dated) - first, 86_400_000);
  const at = (iso: unknown) => `${Math.min(100, Math.max(0, ((day(iso) - first) / span) * 100))}%`;
  const today = Date.now() >= first && Date.now() <= first + span ? `${((Date.now() - first) / span) * 100}%` : null;
  const byId = new Map(doc.tasks.map((x) => [String(x.id), x]));
  const lanes: { id: string; title: string; due: unknown; tasks: Row[] }[] = [
    ...doc.milestones.map((m) => ({ id: String(m.id), title: String(m.title), due: m.due, tasks: doc.tasks.filter((x) => x.milestone === m.id) })),
    { id: "", title: t("Not in a milestone"), due: null, tasks: doc.tasks.filter((x) => !doc.milestones.some((m) => m.id === x.milestone)) },
  ].filter((l) => l.id || l.tasks.length);
  const waiting = doc.tasks.flatMap((x) =>
    ((x.depends_on as string[]) ?? []).map((d) => byId.get(d)).filter((d): d is Row => !!d && d.status !== "done").map((d) => ({ task: x, needs: d })),
  );
  const fmt = (ms: number) => new Date(ms).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

  return (
    <Panel title={t("Timeline")} aside={<span className="text-forge-1 text-forge-text-tertiary">{fmt(first)} – {fmt(first + span)}</span>}>
      <ul className="space-y-3">
        {lanes.map((lane) => (
          <li key={lane.id || "none"} className="grid items-center gap-x-4 gap-y-1 sm:grid-cols-[11rem_minmax(0,1fr)]">
            <p className="truncate text-forge-2 text-forge-text">{lane.title}</p>
            <div className="relative h-7 rounded-forge-sm bg-forge-text/[.05]" role="img"
              aria-label={`${lane.title}: ${lane.tasks.map((x) => `${x.title} ${x.status}${x.due ? ` ${x.due}` : ""}`).join(", ") || t("no tasks yet")}`}>
              {today && <span aria-hidden="true" className="absolute inset-y-0 w-px bg-forge-accent/70" style={{ left: today }} />}
              {lane.tasks.filter((x) => x.due).map((x) => (
                <span key={String(x.id)} title={`${x.title} · ${x.due}`} className={`absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full ${DOT[String(x.status)] ?? DOT.todo}`} style={{ left: at(x.due) }} />
              ))}
              {lane.due ? <span title={`${lane.title} · ${lane.due}`} className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rotate-45 border border-forge-text bg-forge-canvas" style={{ left: at(lane.due) }} /> : null}
            </div>
          </li>
        ))}
      </ul>
      <p className="mt-3 flex flex-wrap gap-x-4 text-forge-1 text-forge-text-tertiary">
        {(["todo", "doing", "blocked", "done"] as const).map((s) => (
          <span key={s} className="inline-flex items-center gap-1.5"><span className={`h-2 w-2 rounded-full ${DOT[s]}`} aria-hidden="true" />{t(s)}</span>
        ))}
        <span>◇ {t("Milestone")}</span>
      </p>
      {waiting.length > 0 && (
        <div className="mt-3 border-t border-forge-text/[.08] pt-3">
          <h4 className="text-forge-2 font-medium text-forge-text">{t("Waiting on unfinished work")}</h4>
          <ul className="mt-1 space-y-1 text-forge-1 text-forge-text-secondary">
            {waiting.map(({ task, needs }) => (
              <li key={`${task.id}-${needs.id}`}>{String(task.title)} → {t("needs")} {String(needs.title)} ({t(String(needs.status))})</li>
            ))}
          </ul>
        </div>
      )}
    </Panel>
  );
}
