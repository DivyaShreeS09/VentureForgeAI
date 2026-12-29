import { useCallback, useEffect, useState } from "react";
import * as api from "../../services/api";
import { placeLabel } from "../../app/places";
import { useLanguage } from "../../context/LanguageContext";
import type { FinanceDocument, FinanceResult, PlanView, Position } from "../../types/planning";
import type { CheckupItem, CheckupStatus } from "../../types/workspace";
import { useGuide } from "../../hooks/useGuide";
import { Icon } from "../../primitives/Icon";
import { NextSteps } from "./NextSteps";
import { Alternatives, DemandLadder, Direction, MoneyBars, Stages, Unresolved } from "./Position";
import { RecordOutcome } from "./RecordOutcome";
import { Notice, describeError, primaryButton, quietButton } from "./ui";
import { Loading, Panel } from "../../primitives/Workspace";

const LABEL: Record<CheckupStatus, string> = { ok: "Adds up", recorded: "Saved, not checked", watch: "Watch", gap: "Needs attention", not_started: "Not started" };
const ORDER: CheckupStatus[] = ["gap", "watch", "not_started", "recorded", "ok"];
const DOT = { ok: "bg-forge-confirmed", recorded: "bg-forge-text/30", watch: "bg-forge-accent", gap: "bg-forge-risk", not_started: "bg-forge-text-tertiary" } as const;

/** The venture overview: where the records point, the one thing to do now and what is still
 * open. No score and no forecast: every line says what was read and where to act. */
export function CheckupPanel({ startupId, onOpen }: { startupId: string; onOpen: (tab: string) => void }) {
  const { t } = useLanguage();
  const guide = useGuide(startupId);
  const [checks, setChecks] = useState<CheckupItem[] | null>(null);
  const [position, setPosition] = useState<Position | null>(null);
  const [finance, setFinance] = useState<PlanView<FinanceDocument, FinanceResult> | null>(null);
  const [note, setNote] = useState("");
  const [concept, setConcept] = useState("");
  const [recording, setRecording] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => api.getCheckup(startupId).then(
    (r) => { setChecks(r.checks); setNote(r.note); setPosition(r.position ?? null); setRecording(false); },
    (e) => setError(describeError(e)),
  ), [startupId]);
  useEffect(() => {
    let current = true;
    void load();
    api.getStartup(startupId).then((s) => current && setConcept(s.description), () => undefined);
    api.getFinance(startupId)?.then((f) => current && setFinance(f), () => undefined);
    return () => { current = false; };
  }, [startupId, load]);
  if (error) return <Notice tone="error">{error}</Notice>;
  if (!checks) return <Loading />;
  const sorted = [...checks].sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status));
  const act = position?.next;
  const p = position?.progress;
  return (
    <section aria-labelledby="checkup-heading" className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-3xl">
          <h2 id="checkup-heading" className="text-forge-4 font-semibold tracking-tight text-forge-text lg:sr-only">{t("Overview")}</h2>
          {concept && <p className="mt-1 text-forge-2 text-forge-text-secondary">{concept}</p>}
        </div>
        <button type="button" className={quietButton} onClick={() => onOpen("blueprint")}>{t("Open the Blueprint")}</button>
      </div>
      {position && act && p && (
        <>
          <Stages position={position} onOpen={onOpen} />
          <div className="grid grid-cols-1 items-start gap-5 break-words lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
            <section aria-labelledby="next-heading" className="rounded-forge-xl border border-forge-accent/60 bg-forge-accent/[.07] p-6 sm:p-7">
              <h3 id="next-heading" className="text-forge-1 font-semibold text-forge-accent">{t("Do this now")}</h3>
              <p className="mt-1.5 text-balance text-forge-5 font-bold leading-snug tracking-tight text-forge-text">{t(act.title)}</p>
              <p className="mt-2 text-forge-2 text-forge-text">{t(act.why)}</p>
              <p className="mt-2 text-forge-1 text-forge-text-secondary"><span className="font-semibold text-forge-text">{t("Done when")}:</span> {t(act.done_when)}</p>
              {recording ? (
                <RecordOutcome startupId={startupId} about={(act.record_from && /“(.+)”/.exec(act.title)?.[1]) || act.title} fromTask={act.record_from} onSaved={() => void load()} onClose={() => setRecording(false)} />
              ) : (
                <div className="mt-5 flex flex-wrap gap-2">
                  {act.record_from
                    ? <button type="button" className={primaryButton} onClick={() => setRecording(true)}>{t("Write down the result")}</button>
                    : <button type="button" className={primaryButton} onClick={() => onOpen(act.tab)}>{t("Open")} {t(placeLabel(act.tab))}</button>}
                  {!act.record_from && position.direction.key === "test" && <button type="button" className={quietButton} onClick={() => setRecording(true)}>{t("I have done a test")}</button>}
                </div>
              )}
            </section>
            <Direction position={position} />
          </div>
          <div className="grid gap-5 md:grid-cols-3">
            <Panel title={t("Do people want it?")}>
              <DemandLadder demand={position.demand} />
              <p className="mt-3 text-forge-1 text-forge-text-secondary">{t(position.demand.does_not_show)}</p>
            </Panel>
            <Panel title={t("Is there enough money?")} aside={<button type="button" className="min-h-[32px] text-forge-1 text-forge-accent underline-offset-4 hover:underline" onClick={() => onOpen("finance")}>{t("Open Finance")}</button>}>
              {finance?.saved ? <MoneyBars capital={finance.result.capital} /> : <p className="text-forge-1 text-forge-text-secondary">{t(position.money.text)}</p>}
            </Panel>
            <Panel title={t("How far along?")}>
              <dl className="grid grid-cols-2 gap-3">
                <div><dd className="text-forge-5 font-bold tabular-nums text-forge-text">{p.tasks_done}<span className="text-forge-2 font-normal text-forge-text-secondary"> / {p.tasks}</span></dd><dt className="text-forge-1 text-forge-text-secondary">{t("tasks done")}</dt></div>
                <div><dd className="text-forge-5 font-bold tabular-nums text-forge-text">{p.outcomes}</dd><dt className="text-forge-1 text-forge-text-secondary">{t("results written down")}</dt></div>
              </dl>
              {p.tasks_done > 0 && p.outcomes === 0 && <p className="mt-2 text-forge-1 text-forge-text-secondary">{t("Work is moving, but nothing has been learned on paper yet.")}</p>}
            </Panel>
          </div>
          <div className="grid grid-cols-1 items-start gap-5 break-words lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
            <Panel title={t("Still open")}><Unresolved position={position} onOpen={onOpen} /></Panel>
            {position.alternatives.length > 0 && <Panel title={t("Other ways to go about it")}><Alternatives position={position} /></Panel>}
          </div>
        </>
      )}
      <details className="rounded-forge-lg metal-panel px-5">
        <summary className="min-h-[52px] cursor-pointer py-3.5 text-forge-2 font-semibold text-forge-text">{t("Every check on your records")}</summary>
          <ul className="divide-y divide-forge-text/10">
            {sorted.map((c) => (
              <li key={`${c.area}${c.found}`}>
                <details className="group text-forge-1 text-forge-text-secondary">
                  <summary className="flex min-h-[48px] cursor-pointer list-none items-center gap-3 py-2">
                    <span aria-hidden="true" className={`h-2.5 w-2.5 shrink-0 rounded-full ${DOT[c.status]}`} />
                    <span className="min-w-0 flex-1">
                      <span className="text-forge-2 font-medium text-forge-text">{t(c.area)}</span>
                      <span className="block">{t(c.found)}</span>
                    </span>
                    <span className="shrink-0 whitespace-nowrap">{t(LABEL[c.status])}</span>
                    <Icon name="chevron" className="h-4 w-4 transition-transform group-open:rotate-180" />
                  </summary>
                  <div className="space-y-1 pb-4 pl-[1.375rem]">
                    <p>{t(c.why)}</p>
                    <p><span className="font-medium text-forge-text">{t("Based on")}:</span> {t(c.based_on)}</p>
                    <p><span className="font-medium text-forge-text">{t("What to do")}:</span> {t(c.next)}</p>
                    <button type="button" className={`${quietButton} !mt-3`} onClick={() => onOpen(c.tab)}>{t("Open")} {t(placeLabel(c.tab))}</button>
                  </div>
                </details>
              </li>
            ))}
          </ul>
          <p className="my-3 text-forge-1 text-forge-text-tertiary">{t(note)}</p>
      </details>
      <details className="rounded-forge-lg metal-panel px-5">
        <summary className="min-h-[52px] cursor-pointer py-3.5 text-forge-2 font-semibold text-forge-text">{t("More places to work")}</summary>
        <div className="pb-5"><NextSteps startupId={startupId} guide={guide} narrow /></div>
      </details>
      <a href={api.ventureExportUrl(startupId)} download className="inline-flex min-h-[44px] items-center text-forge-1 text-forge-text-secondary underline underline-offset-4">{t("Export (JSON)")}</a>
    </section>
  );
}
