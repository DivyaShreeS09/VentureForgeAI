import { useState, type ReactNode } from "react";
import { placeLabel } from "../../app/places";
import { useLanguage } from "../../context/LanguageContext";
import { Icon } from "../../primitives/Icon";
import type { DemandStatus, FinanceResult, Position } from "../../types/planning";
import { inr, quietButton } from "./ui";

const STAGE = {
  understand: "Understand the idea",
  validate: "Check people want it",
  design: "Design it",
  money: "Plan the money",
  launch: "Launch it",
} as const;
const STATE = { done: "Recorded", started: "In progress", open: "Not started" } as const;

/** The five parts of building a venture, and which one the next step belongs to. */
export function Stages({ position, onOpen }: { position: Position; onOpen: (tab: string) => void }) {
  const { t } = useLanguage();
  const now = position.stages.find((s) => s.state !== "done")?.key;
  return (
    <ol aria-label={t("Your path")} className="grid grid-cols-1 gap-2 break-words sm:grid-cols-[repeat(auto-fit,minmax(9rem,1fr))]">
      {position.stages.map((s, i) => (
        <li key={s.key}>
          <button type="button" aria-current={s.key === now ? "step" : undefined} onClick={() => onOpen(s.tab)}
            className={`flex min-h-[56px] w-full items-center gap-3 rounded-forge-md border px-3 py-2 text-left hover-lift ${s.key === now ? "border-forge-accent bg-forge-accent/[.1]" : "border-forge-text/[.1] bg-forge-surface-1"}`}>
            <span aria-hidden="true" className={`grid h-7 w-7 shrink-0 place-items-center rounded-full text-forge-1 font-bold ${s.state === "done" ? "bg-forge-confirmed text-forge-canvas" : s.key === now ? "metal-gold" : "bg-forge-text/[.1] text-forge-text-secondary"}`}>{s.state === "done" ? "✓" : i + 1}</span>
            <span className="min-w-0">
              <span className="block text-forge-1 font-semibold leading-tight text-forge-text">{t(STAGE[s.key])}</span>
              <span className="block text-forge-1 text-forge-text-secondary">{t(STATE[s.state])}</span>
            </span>
          </button>
        </li>
      ))}
    </ol>
  );
}

const RUNGS = ["Assumed", "Heard", "Wanted", "Paid for"];
const RUNG: Record<DemandStatus, number> = { untested: 0, activity: 0, heard: 1, unclear: 1, against: 1, interest: 2, paid: 3 };

/** How far the recorded evidence reaches: from an assumption to people who paid. */
export function DemandLadder({ demand }: { demand: Position["demand"] }) {
  const { t } = useLanguage();
  const at = RUNG[demand.status];
  const tone = demand.status === "against" ? "bg-forge-risk" : at === 3 ? "bg-forge-confirmed" : "bg-forge-accent";
  return (
    <div role="img" aria-label={`${t("Evidence that people want it")}: ${t(RUNGS[at])}`}>
      <div className="grid grid-cols-4 gap-1">
        {RUNGS.map((r, i) => (
          <span key={r}>
            <span className={`block h-2 rounded-full ${i <= at ? tone : "bg-forge-text/[.12]"}`} />
            <span className={`mt-1 block text-forge-1 ${i === at ? "font-semibold text-forge-text" : "text-forge-text-secondary"}`}>{t(r)}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

/** Money needed beside money in hand, on one scale. */
export function MoneyBars({ capital }: { capital: FinanceResult["capital"] }) {
  const { t } = useLanguage();
  const { total, available, surplus_or_shortfall: gap } = capital;
  const top = Math.max(total, available ?? 0, 1);
  const row = (label: string, value: number, tone: string) => (
    <div className="grid grid-cols-[5.5rem_minmax(0,1fr)_auto] items-center gap-2 text-forge-1">
      <span className="text-forge-text-secondary">{label}</span>
      <span className="h-2.5 overflow-hidden rounded-full bg-forge-text/[.1]"><span className={`block h-full rounded-full ${tone}`} style={{ width: `${(value / top) * 100}%` }} /></span>
      <span className="font-semibold tabular-nums text-forge-text">{inr(value)}</span>
    </div>
  );
  return (
    <div className="space-y-1.5">
      {row(t(capital.provisional ? "Needed so far" : "Needed"), total, "bg-[var(--chart-1)]")}
      {available === null ? <p className="text-forge-1 text-forge-text-secondary">{t("Funding not yet confirmed")}</p> : row(t("You have"), available, "bg-[var(--chart-2)]")}
      {gap !== null && gap < 0 && <p className="text-forge-1 font-semibold text-forge-risk">{inr(-gap)} {t("still to find")}</p>}
    </div>
  );
}

/** The direction the records point to, with what it rests on and what would change it. */
export function Direction({ position, children }: { position: Position; children?: ReactNode }) {
  const { t } = useLanguage();
  const { title, reasons, changes_if } = position.direction;
  return (
    <section aria-labelledby="direction" className="rounded-forge-xl metal-panel lit-panel p-6 sm:p-7">
      <h3 className="text-forge-1 font-semibold text-forge-accent">{t("Where the records point")}</h3>
      <p id="direction" className="mt-1.5 text-balance text-forge-5 font-bold leading-snug tracking-tight text-forge-text">{t(title)}</p>
      <ul className="mt-4 space-y-2 text-forge-2 text-forge-text">
        {reasons.map((r) => (
          <li key={r.text} className="flex gap-3"><span aria-hidden="true" className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-forge-accent" /><span>{t(r.text)}</span></li>
        ))}
      </ul>
      <p className="mt-4 border-t border-forge-text/[.1] pt-3 text-forge-1 text-forge-text-secondary"><span className="font-semibold text-forge-text">{t("What would change this")}:</span> {t(changes_if)}</p>
      {children}
    </section>
  );
}

const SHOWN = 3;

export function Unresolved({ position, onOpen }: { position: Position; onOpen: (tab: string) => void }) {
  const { t } = useLanguage();
  const [all, setAll] = useState(false);
  const rows = position.unresolved;
  if (!rows.length) return <p className="text-forge-2 text-forge-text-secondary">{t("The records show no open question. That covers only what is recorded.")}</p>;
  return (
    <>
      <ul className="divide-y divide-forge-text/10">
        {(all ? rows : rows.slice(0, SHOWN)).map((x) => (
          <li key={x.key + x.text}>
            <button type="button" onClick={() => onOpen(x.tab)} className="flex min-h-[52px] w-full items-start gap-3 py-3 text-left hover:bg-forge-text/[.03]">
              <span aria-hidden="true" className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${x.critical ? "bg-forge-risk" : "bg-forge-accent"}`} />
              <span className="min-w-0 flex-1">
                <span className="block text-forge-2 font-medium text-forge-text">{x.critical && <span className="sr-only">{t("Important")}: </span>}{t(x.text)}</span>
                {x.detail && <span className="block text-forge-1 text-forge-text-secondary">{t(x.detail)}</span>}
              </span>
              <span className="hidden shrink-0 text-forge-1 text-forge-text-secondary sm:block">{t(placeLabel(x.tab.split("&")[0]))}</span>
              <Icon name="arrow" className="mt-0.5 h-4 w-4 shrink-0 text-forge-accent" />
            </button>
          </li>
        ))}
      </ul>
      {rows.length > SHOWN && <button type="button" className={`${quietButton} mt-2`} aria-expanded={all} onClick={() => setAll(!all)}>{all ? t("Show fewer") : `${t("Show all")} ${rows.length}`}</button>}
    </>
  );
}

export function Alternatives({ position }: { position: Position }) {
  const { t } = useLanguage();
  return (
    <ul className="space-y-3">
      {position.alternatives.map((a) => (
        <li key={a.text} className="rounded-forge-md bg-forge-text/[.04] px-4 py-3">
          <p className="text-forge-2 text-forge-text">{t(a.text)}</p>
          <p className="mt-0.5 text-forge-1 text-forge-text-secondary">{t(a.detail)}</p>
        </li>
      ))}
    </ul>
  );
}
