import { useEffect, useState } from "react";
import * as api from "../../services/api";
import { placeLabel } from "../../app/places";
import { useLanguage } from "../../context/LanguageContext";
import type { CheckupItem, CheckupStatus } from "../../types/workspace";
import { useGuide } from "../../hooks/useGuide";
import { Icon } from "../../primitives/Icon";
import { NextSteps } from "./NextSteps";
import { Notice, describeError, quietButton } from "./ui";
import { Loading, Panel } from "../../primitives/Workspace";

const LABEL: Record<CheckupStatus, string> = { ok: "Looks fine", watch: "Watch", gap: "Needs attention", not_started: "Not started" };
const ORDER: CheckupStatus[] = ["gap", "watch", "not_started", "ok"];
const DOT = { ok: "bg-forge-confirmed", watch: "bg-forge-accent", gap: "bg-forge-risk", not_started: "bg-forge-text-tertiary" } as const;

/** The venture overview: what the venture is, the one thing to do next, and rule-based checks
 * over its own saved records. There is no score and no forecast: every finding says what was
 * read, why it matters and where to act. */
export function CheckupPanel({ startupId, onOpen }: { startupId: string; onOpen: (tab: string) => void }) {
  const { t } = useLanguage();
  const guide = useGuide(startupId);
  const [checks, setChecks] = useState<CheckupItem[] | null>(null);
  const [note, setNote] = useState("");
  const [concept, setConcept] = useState("");
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let current = true;
    api.getCheckup(startupId).then(
      (r) => current && (setChecks(r.checks), setNote(r.note)),
      (e) => current && setError(describeError(e)),
    );
    api.getStartup(startupId).then((s) => current && setConcept(s.description), () => undefined);
    return () => { current = false; };
  }, [startupId]);
  if (error) return <Notice tone="error">{error}</Notice>;
  if (!checks) return <Loading />;
  const sorted = [...checks].sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status));
  const next = sorted.find((c) => c.status !== "ok");
  return (
    <section aria-labelledby="checkup-heading" className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-3xl">
          <h2 id="checkup-heading" className="text-forge-4 font-semibold tracking-tight text-forge-text lg:sr-only">{t("Overview")}</h2>
          {concept && <p className="mt-1 text-forge-2 text-forge-text-secondary">{concept}</p>}
        </div>
        <button type="button" className={quietButton} onClick={() => onOpen("blueprint")}>{t("Open the Blueprint")}</button>
      </div>
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <div className="space-y-5">
        <div className="lit-panel rounded-forge-xl metal-panel p-6 sm:p-8">
          <h3 className="text-forge-1 font-semibold text-forge-accent">{t("Next step")}</h3>
          {next ? (
            <>
              <p className="mt-2 max-w-xl text-forge-4 font-semibold leading-snug text-forge-text">{t(next.found)}</p>
              <p className="mt-2 max-w-xl text-forge-2 text-forge-text-secondary">{t(next.next)}</p>
              <button type="button" className="mt-5 min-h-[44px] rounded-forge-md metal-gold px-5 text-forge-2 font-semibold" onClick={() => onOpen(next.tab)}>{t("Open")} {t(placeLabel(next.tab))}</button>
            </>
          ) : (
            <p className="mt-2 text-forge-3 text-forge-text">{t("Nothing needs attention. Keep your records current.")}</p>
          )}
        </div>
        <NextSteps startupId={startupId} guide={guide} narrow />
        </div>
        <Panel title={t("Where things stand")}>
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
          <p className="mt-3 text-forge-1 text-forge-text-tertiary">{t(note)}</p>
        </Panel>
      </div>
      <a href={api.ventureExportUrl(startupId)} download className="inline-flex min-h-[44px] items-center text-forge-1 text-forge-text-secondary underline underline-offset-4">{t("Export (JSON)")}</a>
    </section>
  );
}
