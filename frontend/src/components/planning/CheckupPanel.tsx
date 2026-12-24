import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../../services/api";
import { placeLabel } from "../../app/places";
import { useLanguage } from "../../context/LanguageContext";
import type { CheckupItem, CheckupStatus } from "../../types/workspace";
import { useGuide } from "../../hooks/useGuide";
import { NextSteps } from "./NextSteps";
import { Notice, describeError, quietButton } from "./ui";
import { Loading } from "../../primitives/Workspace";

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
        <div className="flex flex-wrap gap-2">
          <Link to={`/startups/${startupId}/status`} className={quietButton}>{t("Business report")}</Link>
          <a href={api.ventureExportUrl(startupId)} download className={quietButton}>{t("Export (JSON)")}</a>
        </div>
      </div>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <div className="lit-panel rounded-forge-xl metal-panel p-6 sm:p-8">
          <h3 className="text-forge-1 font-semibold text-forge-accent">{t("Next step")}</h3>
          {next ? (
            <>
              <p className="mt-2 max-w-xl text-forge-4 font-semibold leading-snug text-forge-text">{next.found}</p>
              <p className="mt-2 max-w-xl text-forge-2 text-forge-text-secondary">{t(next.next)}</p>
              <button type="button" className="mt-5 min-h-[44px] rounded-forge-md metal-gold px-5 text-forge-2 font-semibold" onClick={() => onOpen(next.tab)}>{t("Open")} {t(placeLabel(next.tab))}</button>
            </>
          ) : (
            <p className="mt-2 text-forge-3 text-forge-text">{t("Nothing needs attention. Keep your records current.")}</p>
          )}
        </div>
        <dl className="grid grid-cols-2 gap-3">
          {ORDER.map((s) => (
            <div key={s} className="flex flex-col justify-between rounded-forge-lg metal-panel p-4">
              <dt className="flex items-center gap-2 text-forge-1 text-forge-text-secondary">
                <span aria-hidden="true" className={`h-2.5 w-2.5 rounded-full ${DOT[s]}`} />{t(LABEL[s])}
              </dt>
              <dd className="mt-2 text-forge-6 font-semibold leading-none tabular-nums text-forge-text">{checks.filter((c) => c.status === s).length}</dd>
            </div>
          ))}
        </dl>
      </div>
      <NextSteps startupId={startupId} guide={guide} />
      <div>
        <h3 className="text-forge-3 font-semibold text-forge-text">{t("Venture checkup")}</h3>
        <p className="text-forge-1 text-forge-text-tertiary">{t(note)}</p>
      </div>
      <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {sorted.map((c) => (
          <li key={c.area} className="flex flex-col rounded-forge-lg metal-panel p-5">
            <p className="flex items-center justify-between gap-3">
              <span className="text-forge-3 font-semibold text-forge-text">{t(c.area)}</span>
              <span className="flex shrink-0 items-center gap-1.5 whitespace-nowrap text-forge-1 text-forge-text-secondary"><span aria-hidden="true" className={`h-2 w-2 rounded-full ${DOT[c.status]}`} />{t(LABEL[c.status])}</span>
            </p>
            <p className="mt-2 grow text-forge-2 text-forge-text-secondary">{c.found}</p>
            <details className="mt-3 text-forge-1 text-forge-text-tertiary">
              <summary className="min-h-[36px] cursor-pointer py-1 text-forge-text-secondary">{t("Why it matters")}</summary>
              <dl className="space-y-1">
                <div><dt className="sr-only">{t("Why it matters")}</dt><dd>{t(c.why)}</dd></div>
                <div><dt className="inline font-medium text-forge-text-secondary">{t("Based on")}: </dt><dd className="inline">{t(c.based_on)}</dd></div>
                <div><dt className="inline font-medium text-forge-text-secondary">{t("What to do")}: </dt><dd className="inline">{t(c.next)}</dd></div>
              </dl>
            </details>
            <button type="button" className={`${quietButton} mt-3 self-start`} onClick={() => onOpen(c.tab)}>{t("Open")} {t(placeLabel(c.tab))}</button>
          </li>
        ))}
      </ul>
    </section>
  );
}
