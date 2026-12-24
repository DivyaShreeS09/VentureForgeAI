import { useCallback, useEffect, useState, type ReactNode } from "react";
import * as api from "../../services/api";
import { Link } from "react-router-dom";
import { useLanguage } from "../../context/LanguageContext";
import { rows } from "../../discovery/questions";
import { humanizeKey } from "../assistant/MemoryPanel";
import { useGuide } from "../../hooks/useGuide";
import type { Fact } from "../../types/assistant";
import type { ExecutionDoc } from "../../types/execution";
import type { FinanceResult } from "../../types/planning";
import { VentureCover } from "../brand/VentureCover";
import { Loading, Figure } from "../../primitives/Workspace";
import { describeError, downloadText, inputClass, inr, quietButton } from "./ui";

const FROM: Record<string, string> = {
  confirmed: "Confirmed by you", user_provided: "Your answer", retrieved: "From a source", calculated: "Calculated",
  ai_suggestion: "Suggested by the assistant", assumption: "Assumption",
};
const STANDING = { confirmed: "You confirmed this", preference: "What you would like", open: "Still open" } as const;
const LINK = "min-h-[44px] text-forge-1 font-medium text-forge-accent underline-offset-4 hover:underline";
const cell = (row: Record<string, unknown>, ...keys: string[]) => String(keys.map((k) => row[k]).find((v) => v) ?? "");

interface Data {
  name: string;
  description: string;
  facts: Fact[];
  result: FinanceResult | null;
  procurement: { one_time: number; monthly: number } | null;
  execution: ExecutionDoc | null;
}

const SECTIONS = ["Concept", "Your direction", "Facts about the venture", "Money", "Risks", "Launch roadmap", "Customers, competitors and market"];
const anchor = (title: string) => `blueprint-${SECTIONS.indexOf(title)}`;

function Section({ title, basis, action, children }: { title: string; basis: string; action?: ReactNode; children: ReactNode }) {
  const { t } = useLanguage();
  return (
    <section id={anchor(title)} className="scroll-mt-6 space-y-3 rounded-forge-lg metal-panel p-6 sm:p-8 print:break-inside-avoid">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-forge-5 font-bold tracking-tight text-forge-text"><span aria-hidden="true" className="mr-3 text-forge-accent">{SECTIONS.indexOf(title) + 1}</span>{t(title)}</h3>
        <span className="text-forge-1 text-forge-text-tertiary">{t(basis)}</span>
      </div>
      {children}
      {action && <div className="print:hidden">{action}</div>}
    </section>
  );
}

/** The business blueprint: one readable document assembled live from the venture's own saved
 * records, so a change made in Finance, Procurement, Launch plan or the assistant's memory shows
 * here at once. It states what is recorded and says where nothing is; it invents nothing. */
export function Blueprint({ startupId, canWrite, onOpen }: { startupId: string; canWrite: boolean; onOpen: (workspace: string) => void }) {
  const { t } = useLanguage();
  const guide = useGuide(startupId);
  const [data, setData] = useState<Data | null>(null);
  const [editing, setEditing] = useState<{ name: string; description: string } | null>(null);
  const [factEdit, setFactEdit] = useState<{ key: string; value: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [startup, facts, finance, execution] = await Promise.allSettled([
      api.getStartup(startupId), api.listMemory(startupId), api.getFinance(startupId), api.getExecution(startupId),
    ]);
    if (startup.status === "rejected") throw startup.reason;
    const money = finance.status === "fulfilled" && finance.value.saved ? finance.value.result : null;
    setData({
      name: startup.value.name,
      description: startup.value.description,
      facts: facts.status === "fulfilled" ? facts.value.filter((f) => f.is_current && f.source !== "discovery") : [],
      result: money,
      procurement: money?.procurement_included ?? null,
      execution: execution.status === "fulfilled" ? execution.value.document : null,
    });
  }, [startupId]);
  useEffect(() => void load().catch((e) => setError(describeError(e))), [load]);

  if (!data) return error ? <p role="alert" className="text-forge-risk">{error}</p> : <Loading />;
  const { result, execution } = data;
  const risks = execution?.risks ?? [];
  const milestones = execution?.milestones ?? [];
  const tasks = execution?.tasks ?? [];
  const done = tasks.filter((x) => x.status === "done").length;

  const saveConcept = async () => {
    if (!editing) return;
    setError(null);
    try {
      await api.updateStartup(startupId, editing.name, editing.description);
      setEditing(null);
      await load();
    } catch (e) {
      setError(describeError(e));
    }
  };
  const saveFact = async () => {
    if (!factEdit?.value.trim()) return;
    setError(null);
    try {
      await api.saveMemory(startupId, factEdit.key, factEdit.value.trim());
      setFactEdit(null);
      await load();
    } catch (e) {
      setError(describeError(e));
    }
  };
  const markdown = () => [
    `# ${data.name}`, "", data.description, "",
    ...(guide?.answers.length ? ["## Direction", ...guide.answers.map((a) => `- ${a.topic}: ${a.value || "not decided yet"} (${STANDING[a.standing].toLowerCase()})`), ""] : []),
    "## What is recorded about the venture", ...(data.facts.length ? data.facts.map((f) => `- ${humanizeKey(f.key)}: ${f.value} (${t(FROM[f.provenance] ?? f.provenance)})`) : ["- Nothing recorded yet."]), "",
    "## Money",
    ...(result ? [
      `- Capital needed: ${inr(result.capital.total)}`, `- Available: ${inr(result.capital.available)}`,
      `- ${result.capital.surplus_or_shortfall < 0 ? "Short by" : "To spare"}: ${inr(Math.abs(result.capital.surplus_or_shortfall))}`,
      result.break_even?.available ? `- Break-even: ${Math.ceil(result.break_even.units_per_month ?? 0)} sales a month (about ${inr(result.break_even.revenue_per_month ?? 0)})` : `- Break-even: ${result.break_even?.reason ?? "not calculated"}`,
      "- These are your own figures, calculated by fixed arithmetic. They are not a forecast.",
    ] : ["- No finance plan is saved yet."]), "",
    "## Risks", ...(risks.length ? risks.map((r) => `- ${cell(r, "description", "title")} (rating ${cell(r, "rating") || "not rated"})`) : ["- None recorded."]), "",
    "## Launch plan", ...(milestones.length ? milestones.map((m) => `- Milestone: ${cell(m, "title")}${m.due ? ` by ${m.due}` : ""}`) : ["- No milestones yet."]),
    `- Tasks done: ${done} of ${tasks.length}`, "",
    "_Assembled from the venture's saved records. Estimates and assumptions are labelled in the app._",
  ].join("\n");

  const short = result ? result.capital.surplus_or_shortfall < 0 : false;
  return (
    <div className="space-y-5">
      {error && <p role="alert" className="text-forge-risk">{error}</p>}
      <header className="overflow-hidden rounded-forge-xl metal-panel">
        <VentureCover id={startupId} name={data.name} className="h-36 w-full sm:h-44" />
        <div className="p-6 sm:p-8">
          <p className="text-forge-1 font-semibold text-forge-accent">{t("Business blueprint")}</p>
          <h2 className="mt-1 text-forge-7 font-bold tracking-tight leading-tight text-forge-text">{data.name}</h2>
          <p className="mt-2 max-w-3xl text-forge-3 text-forge-text-secondary line-clamp-3">{data.description}</p>
          <div className="mt-5 flex flex-wrap items-center gap-2 print:hidden">
            <button type="button" className={quietButton} onClick={() => window.print()}>{t("Print or save as PDF")}</button>
            <button type="button" className={quietButton} onClick={() => downloadText(`${data.name.replace(/\W+/g, "-")}-blueprint.md`, markdown(), "text/markdown")}>{t("Download (Markdown)")}</button>
          </div>
        </div>
      </header>
      {result && (
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Figure label={t("Capital needed")} value={inr(result.capital.total)} />
          <Figure label={t("Funds available")} value={inr(result.capital.available)} />
          <Figure label={short ? t("Shortfall") : t("Left over")} value={inr(Math.abs(result.capital.surplus_or_shortfall))} tone={short ? "text-forge-risk" : "text-forge-confirmed"} />
          <Figure label={t("Break-even")} value={result.break_even?.available ? Math.ceil(result.break_even.units_per_month ?? 0).toLocaleString("en-IN") : "—"} note={result.break_even?.available ? t("sales a month") : undefined} />
        </dl>
      )}
      <div className="grid items-start gap-6 lg:grid-cols-[13rem_minmax(0,1fr)]">
      <nav aria-label={t("Contents")} className="lg:sticky lg:top-6 print:hidden">
        <p className="mb-2 text-forge-1 text-forge-text-tertiary">{t("Contents")}</p>
        <ol className="flex flex-wrap gap-x-4 text-forge-1 lg:block">
          {SECTIONS.map((x, i) => (
            <li key={x}><a href={`#blueprint-${i}`} className="flex min-h-[40px] items-center gap-3 rounded-forge-sm text-forge-text-secondary hover:text-forge-text"><span aria-hidden="true" className="text-forge-accent">{i + 1}</span>{t(x)}</a></li>
          ))}
        </ol>
        <p className="mt-3 hidden text-forge-1 text-forge-text-tertiary lg:block">{t("Assembled from your saved records. Edit anything here or in its own workspace and the other updates at once.")}</p>
      </nav>
      <div className="min-w-0 space-y-4">
      <Section title="Concept" basis="Your words" action={canWrite && !editing && <button type="button" className={LINK} onClick={() => setEditing({ name: data.name, description: data.description })}>{t("Edit")}</button>}>
        {editing ? (
          <div className="space-y-2">
            <label className="block text-forge-1 text-forge-text-secondary">{t("Name")}<input className={inputClass} value={editing.name} maxLength={200} onChange={(e) => setEditing({ ...editing, name: e.target.value })} /></label>
            <label className="block text-forge-1 text-forge-text-secondary">{t("What is it?")}<textarea className={`${inputClass} min-h-[110px]`} value={editing.description} maxLength={5000} onChange={(e) => setEditing({ ...editing, description: e.target.value })} /></label>
            <div className="flex gap-2"><button type="button" className={quietButton} disabled={!editing.name.trim() || editing.description.trim().length < 10} onClick={() => void saveConcept()}>{t("Save")}</button><button type="button" className={quietButton} onClick={() => setEditing(null)}>{t("Cancel")}</button></div>
          </div>
        ) : (<><p className="text-forge-3 text-forge-text">{data.name}</p><p className="text-forge-2 text-forge-text-secondary">{data.description}</p></>)}
      </Section>

      <Section title="Your direction" basis="Your answers" action={canWrite && <Link to={`/ventures/${startupId}/answers`} className={`${LINK} inline-flex items-center`}>{t("Change my answers")}</Link>}>
        {!guide?.discovery ? <p className="text-forge-2 text-forge-text-secondary">{t("Answer the seven questions to set the direction.")}</p> : (
          <dl className="grid gap-x-8 sm:grid-cols-2">
            {rows(guide.discovery).map((a) => (
              <div key={a.label} className="border-t border-forge-text/10 py-2">
                <dt className="text-forge-1 text-forge-text-tertiary">{t(a.label)} · {t(STANDING[a.standing])}</dt>
                <dd className="text-forge-2 text-forge-text first-letter:uppercase">{a.values.map((v) => t(v)).join(", ") || t("Not decided yet")}</dd>
              </div>
            ))}
          </dl>
        )}
        {guide?.label && <p className="text-forge-1 text-forge-text-secondary">{t("My reading of it")} ({t("estimate")}): {guide.label}</p>}
      </Section>

      <Section title="Facts about the venture" basis="Customers, place, budget and more, as recorded" action={<button type="button" className={LINK} onClick={() => onOpen("location")}>{t("Compare locations")}</button>}>
        {data.facts.length === 0 ? <p className="text-forge-2 text-forge-text-secondary">{t(guide?.answers.length ? "Nothing beyond your answers yet. What you tell the assistant is kept here." : "Nothing is recorded yet. Tell the assistant about your customers, place and budget, or save them here.")}</p> : (
          <ul className="space-y-1">
            {data.facts.map((f) => (
              <li key={f.id} className="flex flex-wrap items-center justify-between gap-2 text-forge-2">
                {factEdit?.key === f.key ? (
                  <><span className="text-forge-text-secondary">{f.key}</span>
                    <input className={`${inputClass} max-w-xs`} aria-label={f.key} value={factEdit.value} onChange={(e) => setFactEdit({ key: f.key, value: e.target.value })} />
                    <span className="flex gap-2"><button type="button" className={LINK} onClick={() => void saveFact()}>{t("Save")}</button><button type="button" className={LINK} onClick={() => setFactEdit(null)}>{t("Cancel")}</button></span></>
                ) : (
                  <><span><span className="text-forge-text-secondary">{t(humanizeKey(f.key))}:</span> {f.value} <span className="text-forge-1 text-forge-text-tertiary">· {t(FROM[f.provenance] ?? f.provenance)}</span></span>
                    {canWrite && <button type="button" className={`${LINK} print:hidden`} onClick={() => setFactEdit({ key: f.key, value: f.value })}>{t("Edit")}</button>}</>
                )}
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Money" basis="Your figures, fixed arithmetic" action={<button type="button" className={LINK} onClick={() => onOpen("finance")}>{t("Adjust the budget and assumptions")}</button>}>
        {result ? (
          <ul className="space-y-1 text-forge-2">
            <li>{t("Capital needed")}: <strong>{inr(result.capital.total)}</strong> · {t("available")} {inr(result.capital.available)} · {result.capital.surplus_or_shortfall < 0 ? t("short by") : t("to spare")} {inr(Math.abs(result.capital.surplus_or_shortfall))}</li>
            <li>{result.break_even?.available ? `${t("Break-even")}: ${Math.ceil(result.break_even.units_per_month ?? 0).toLocaleString("en-IN")} ${t("sales a month")} (≈ ${inr(result.break_even.revenue_per_month ?? 0)})` : `${t("Break-even")}: ${result.break_even?.reason ?? t("not calculated")}`}</li>
            {data.procurement && <li>{t("Chosen equipment")}: {inr(data.procurement.one_time)} {t("up front")}, {inr(data.procurement.monthly)} {t("a month")}</li>}
          </ul>
        ) : <p className="text-forge-2 text-forge-text-secondary">{t("No finance plan is saved yet.")}</p>}
      </Section>

      <Section title="Risks" basis="From your launch plan" action={<button type="button" className={LINK} onClick={() => onOpen("execution")}>{t("Open the launch plan")}</button>}>
        {risks.length ? <ul className="list-disc pl-5 text-forge-2">{risks.map((r, i) => <li key={i}>{cell(r, "description", "title")}</li>)}</ul> : <p className="text-forge-2 text-forge-text-secondary">{t("No risks are recorded yet.")}</p>}
      </Section>

      <Section title="Launch roadmap" basis="From your launch plan">
        {milestones.length ? <ul className="list-disc pl-5 text-forge-2">{milestones.map((m, i) => <li key={i}>{cell(m, "title")}{m.due ? ` · ${m.due}` : ""}</li>)}</ul> : <p className="text-forge-2 text-forge-text-secondary">{t("No milestones yet.")}</p>}
        <p className="text-forge-2 text-forge-text-secondary">{done} {t("of")} {tasks.length} {t("tasks done")}</p>
      </Section>

      <Section title="Customers, competitors and market" basis="Researched evidence, with sources" action={<button type="button" className={LINK} onClick={() => onOpen("research")}>{t("Explore competitors and customers")}</button>}>
        <p className="text-forge-2 text-forge-text-secondary">{t("Mapped places and publications are in Research. Mapped counts are not demand.")}</p>
      </Section>
      </div>
      </div>
    </div>
  );
}
