import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import type { Basis, BlueprintBlock, BlueprintDocument, BlueprintVersion, BlueprintView, Position, Statement } from "../../types/planning";
import { Figure, Loading, Meter } from "../../primitives/Workspace";
import { DesignPicture, Still, customersOf, designsOf, useDeckRecords, type DeckRecords } from "./DeckVisuals";
import { VentureCover } from "../brand/VentureCover";
import { BlueprintPaper } from "./BlueprintPaper";
import { PitchDeck } from "./PitchDeck";
import { Roadmap } from "./Roadmap";
import { BASES, BasisTag, basisLabel } from "./BasisTag";
import { Notice, describeError, downloadText, inputClass, inr, primaryButton, quietButton, shortDate } from "./ui";

const LINK = "min-h-[44px] text-forge-1 font-medium text-forge-accent underline-offset-4 hover:underline print:hidden";
const SHOWN = 5;

type Translate = (text: string) => string;

/** The same document as text, for a file that opens anywhere. */
export function toMarkdown(doc: BlueprintDocument, introduction: string, t: Translate): string {
  const lines = [`# ${doc.name}`, "", ...(introduction ? [introduction, ""] : []), doc.description, ""];
  if (doc.figures) {
    const { total, available, surplus_or_shortfall: gap, break_even_units: even } = doc.figures;
    lines.push(`- ${t("Capital needed")}: ${inr(total)}`, `- ${t("Money available")}: ${available !== null ? inr(available) : t("Funding not yet confirmed")}`);
    if (gap !== null) lines.push(`- ${t(gap < 0 ? "Still to find" : "Left over")}: ${inr(Math.abs(gap))}`);
    lines.push(`- ${t("Break-even")}: ${even ? `${even.toLocaleString("en-IN")} ${t(doc.figures.volume ?? "sales a month")}` : t("not calculated")}`, "");
  }
  if (doc.position) {
    const { direction, demand, next, unresolved, alternatives } = doc.position;
    lines.push(`## ${t("Summary")}`, "", `**${t(direction.title)}**`, "", ...direction.reasons.map((r) => `- ${t(r.text)}`), `- ${t("What would change this")}: ${t(direction.changes_if)}`, "");
    const customers = customersOf(doc);
    if (customers.length) lines.push(`**${t("Who it is for")}**`, "", ...customers.map((x) => `- ${t(x.text)} (${t(basisLabel(x.basis))})`), "");
    lines.push(`**${t("Do people want it?")}** ${t(demand.title)}. ${t(demand.does_not_show)}`, "", `**${t("Do this now")}** ${t(next.title)}. ${t("Done when")}: ${t(next.done_when)}`, "");
    if (unresolved.length) lines.push(`**${t("Still open")}**`, "", ...unresolved.map((x) => `- ${t(x.text)}${x.detail ? ` ${t(x.detail)}` : ""}`), "");
    if (alternatives.length) lines.push(`**${t("Other ways to go about it")}**`, "", ...alternatives.map((x) => `- ${t(x.text)}`), "");
  }
  doc.sections.forEach((section, i) => {
    lines.push(`## ${i + 1}. ${t(section.title)}`, "");
    for (const block of section.blocks) {
      lines.push(`### ${t(block.title)}`, "");
      if (!block.statements.length) lines.push(`_${t(block.empty)}_`);
      for (const s of block.statements) {
        lines.push(`- ${s.text} (${t(basisLabel(s.basis))})${s.detail ? ` ${s.detail}` : ""}${s.link.startsWith("http") ? ` ${s.link}` : ""}`);
      }
      lines.push("");
    }
    if (section.id === "next") for (const m of doc.milestones) lines.push(`- ${m.title}${m.due ? ` · ${shortDate(m.due)}` : ""} · ${m.done}/${m.tasks}`);
  });
  return lines.join("\n");
}

/** The first assessment is not a workspace, and answers and memory have pages of their own. */
function OpenLink({ startupId, assessmentId, to, children, onOpen }: { startupId: string; assessmentId: string | null; to: string; children: ReactNode; onOpen: (tab: string) => void }) {
  const page = {
    answers: `/ventures/${startupId}/answers`,
    assistant: `/ventures/${startupId}/assistant`,
    assessment: assessmentId ? `/analyses/${assessmentId}` : `/startups/${startupId}/status`,
  }[to];
  return page
    ? <Link to={page} className={`${LINK} inline-flex items-center`}>{children}</Link>
    : <button type="button" className={LINK} onClick={() => onOpen(to)}>{children}</button>;
}

function Row({ s, tag, onOpen }: { s: Statement; tag: boolean; onOpen?: (tab: string) => void }) {
  const { t } = useLanguage();
  const text = "text-left text-forge-text first-letter:uppercase";
  return (
    <>
      {s.link.startsWith("http")
        ? <a href={s.link} target="_blank" rel="noreferrer" className={`${text} underline underline-offset-4`}>{s.text}</a>
        : s.link && onOpen
          ? <button type="button" className={`${text} underline decoration-forge-accent underline-offset-4`} onClick={() => onOpen(s.link)}>{t(s.text)}</button>
          : <p className={`${text} break-words`}>{t(s.text)}</p>}
      {(tag || s.detail) && (
        <p className="text-forge-1 text-forge-text-secondary">
          {tag && <BasisTag basis={s.basis} />}{tag && s.detail && " · "}{t(s.detail)}
        </p>
      )}
    </>
  );
}

function Block({ block, action, onOpen }: { block: BlueprintBlock; action?: ReactNode; onOpen?: (tab: string) => void }) {
  const { t } = useLanguage();
  const [all, setAll] = useState(false);
  const { statements } = block;
  // One origin for the whole block is said once, beside its heading.
  const same = statements.length > 0 && statements.every((s) => s.basis === statements[0].basis);
  return (
    <div className={`${statements.length ? "" : "hidden print:block "}border-t border-forge-text/10 py-4 first:border-t-0 first:pt-0 sm:grid sm:grid-cols-[11rem_minmax(0,1fr)] sm:gap-6 print:break-inside-avoid`}>
      <div className="mb-2">
        <h4 className="text-forge-2 font-semibold text-forge-text">{t(block.title)}</h4>
        {same && <BasisTag basis={statements[0].basis} />}
      </div>
      <div className="min-w-0 text-forge-2">
        {statements.length === 0 && <p className="text-forge-text-tertiary">{t(block.empty)}</p>}
        <ul className="space-y-2.5">
          {statements.map((s, i) => (
            <li key={i} className={i >= SHOWN && !all ? "hidden print:list-item" : ""}><Row s={s} tag={!same} onOpen={block.tab ? undefined : onOpen} /></li>
          ))}
        </ul>
        <div className="flex flex-wrap gap-x-5">
          {statements.length > SHOWN && <button type="button" className={LINK} aria-expanded={all} onClick={() => setAll(!all)}>{all ? t("Show fewer") : `${t("Show all")} ${statements.length}`}</button>}
          {action}
        </div>
      </div>
    </div>
  );
}

function Money({ figures }: { figures: NonNullable<BlueprintDocument["figures"]> }) {
  const { t } = useLanguage();
  const { available, surplus_or_shortfall: gap, break_even_units: even } = figures;
  return (
    <div className="space-y-4">
      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Figure label={t(figures.provisional ? "Needed so far" : "Capital needed")} value={inr(figures.total)} note={figures.provisional ? t("Provisional: some costs are not entered") : undefined} />
        {available === null || gap === null ? (
          <div className="col-span-2"><Figure label={t("Money available")} value={t("Funding not yet confirmed")} /></div>
        ) : (
          <>
            <Figure label={t("Money available")} value={inr(available)} />
            <Figure label={t(gap >= 0 ? "Left over" : "Still to find")} value={inr(Math.abs(gap))} tone={gap < 0 ? "text-forge-risk" : "text-forge-confirmed"} />
          </>
        )}
        <Figure label={t("Break-even")} value={even ? even.toLocaleString("en-IN") : "—"} note={t(even ? figures.volume ?? "sales a month" : "not calculated")} />
      </dl>
      <Meter
        label={t("Capital needed")}
        parts={[
          { label: t("Setup (one-time)"), value: figures.one_time_costs, display: inr(figures.one_time_costs) },
          { label: t("Working capital"), value: figures.working_capital, display: inr(figures.working_capital) },
          { label: t("Emergency reserve"), value: figures.emergency_reserve, display: inr(figures.emergency_reserve) },
        ]}
      />
    </div>
  );
}

function Milestones({ doc }: { doc: BlueprintDocument }) {
  const { t } = useLanguage();
  if (!doc.milestones.length) return null;
  return (
    <ol className="mb-5 grid gap-x-6 gap-y-4 sm:grid-cols-2 lg:grid-cols-3" aria-label={t("Milestones")}>
      {doc.milestones.map((m) => (
        <li key={m.id} className="print:break-inside-avoid">
          <p className="text-forge-1 text-forge-text-secondary">{m.due ? shortDate(m.due) : t("no date")}</p>
          <p className="text-forge-2 font-semibold text-forge-text">{m.title}</p>
          <div aria-hidden="true" className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-forge-text/[.1]"><div className="h-full rounded-full bg-[var(--chart-1)]" style={{ width: `${m.percent ?? 0}%` }} /></div>
          <p className="mt-1 text-forge-1 text-forge-text-tertiary">{m.tasks ? `${m.done} ${t("of")} ${m.tasks} ${t("tasks done")}` : t("no tasks yet")}</p>
        </li>
      ))}
    </ol>
  );
}

const GROUPS: [string, Basis[]][] = [["Recorded or calculated", ["user", "calculation", "source"]], ["Assumed or suggested", ["assumption", "suggestion", "unverified"]], ["Still unknown", ["unknown"]]];

/** The whole venture in a minute: its position, not the working behind it, which Overview shows. */
function ExecutiveSummary({ doc, position: p, basis, onOpen }: { doc: BlueprintDocument; position: Position; basis: BlueprintView["basis"]; onOpen?: (tab: string) => void }) {
  const { t } = useLanguage();
  const first = p.unresolved.filter((x) => !["demand", "money"].includes(x.key)).slice(0, 3);
  const customers = customersOf(doc);
  const rows: [string, ReactNode][] = [
    ...(customers.length ? [["Who it is for", <ul key="who" className="space-y-1">{customers.map((x) => <li key={x.text}>{t(x.text)} <BasisTag basis={x.basis} /></li>)}</ul>] as [string, ReactNode]] : []),
    ["Recommendation", <><strong className="text-forge-3 font-semibold">{t(p.direction.title)}</strong><br />{t("What would change this")}: {t(p.direction.changes_if)}</>],
    ["Demand", <>{t(p.demand.title)}. {t(p.demand.does_not_show)}</>],
    ["Money", t(p.money.text)],
    ["Next step", <>{t(p.next.title)}. {t("Done when")}: {t(p.next.done_when)}</>],
    ...(first.length ? [["Risks and open questions", <ul key="first" className="space-y-1">{first.map((x) => <li key={x.text}>{t(x.text)} {t(x.detail)}</li>)}</ul>] as [string, ReactNode]] : []),
    ["What this rests on", GROUPS.map(([label, bases]) => [t(label), bases.reduce((n, b) => n + (basis[b] ?? 0), 0)] as const).filter(([, n]) => n).map(([label, n]) => `${label}: ${n}`).join(" · ")],
  ];
  return (
    <div className="rounded-forge-lg metal-panel p-5 sm:p-8">
      <h3 className="text-forge-5 font-bold tracking-tight text-forge-text">{t("Executive summary")}</h3>
      <dl className="mt-4 divide-y divide-forge-text/10 text-forge-2 text-forge-text">
        {rows.map(([label, value]) => (
          <div key={label} className="py-3 sm:grid sm:grid-cols-[11rem_minmax(0,1fr)] sm:gap-6"><dt className="font-semibold text-forge-accent">{t(label)}</dt><dd>{value}</dd></div>
        ))}
      </dl>
      {onOpen && <button type="button" className={LINK} onClick={() => onOpen("overview")}>{t("See the reasons and the other ways in Overview")}</button>}
    </div>
  );
}

/** What is proposed, as saved in the studios. */
function Designs({ records, still, onOpen }: { records: DeckRecords; still: string; onOpen: (tab: string) => void }) {
  const { t } = useLanguage();
  const designs = designsOf(records);
  if (!designs.length) return null;
  return (
    <section aria-label={t("The design")} className="rounded-forge-lg metal-panel p-5 sm:p-8">
      <h3 className="text-forge-5 font-bold tracking-tight text-forge-text">{t("The design")}</h3>
      <div className={`mt-4 grid gap-6 ${designs.length > 1 ? "lg:grid-cols-2" : ""}`}>
        {designs.map((one, i) => <div key={i} className="h-[20rem] min-w-0"><DesignPicture records={one} still={still} /></div>)}
      </div>
      <p className="mt-3 text-forge-1 text-forge-text-secondary">{t("A concept drawing. It has not been checked by an engineer, architect or safety officer.")}</p>
      <button type="button" className={LINK} onClick={() => onOpen("design")}>{t("Open the design")}</button>
    </section>
  );
}

/** The Venture Blueprint: the one document that brings the whole venture together. It is read from
 * the saved records each time, so it always agrees with them, and every statement says where it
 * comes from. People can write an introduction, and save versions to come back to. */
export function Blueprint({ startupId, canWrite, onOpen }: { startupId: string; canWrite: boolean; onOpen: (workspace: string) => void }) {
  const { t } = useLanguage();
  const [view, setView] = useState<BlueprintView | null>(null);
  const [old, setOld] = useState<BlueprintVersion | null>(null);
  const [editing, setEditing] = useState<{ name: string; description: string; introduction: string } | null>(null);
  const [busy, setBusy] = useState(false);
  // The six parts fold, so the document can be scanned; print shows them all.
  const [unfolded, setUnfolded] = useState<string[]>([]);
  const [deck, setDeck] = useState(false);
  const records = useDeckRecords(startupId);
  const [still, setStill] = useState("");
  const [error, setError] = useState<string | null>(null);

  const attempt = useCallback(async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(describeError(e));
    } finally {
      setBusy(false);
    }
  }, []);
  useEffect(() => {
    setView(null);
    setOld(null);
    setEditing(null);
    void attempt(async () => setView(await api.getBlueprint(startupId)));
  }, [startupId, attempt]);

  const suggest = () => attempt(async () => { setView(await api.suggestIdeas(startupId)); setUnfolded((u) => [...u, "worth", "next"]); });

  if (!view) return error ? <Notice tone="error">{error}</Notice> : <Loading />;
  const { document: doc, basis, introduction } = old ?? view;

  const saveVersion = (words: string, summary: string) => attempt(async () => setView(await api.saveBlueprint(startupId, words, summary, view.versions[0]?.version ?? 0)));
  const saveEdit = () =>
    editing && attempt(async () => {
      if (editing.name.trim() !== doc.name || editing.description.trim() !== doc.description) await api.updateStartup(startupId, editing.name.trim(), editing.description.trim());
      setView(await api.saveBlueprint(startupId, editing.introduction, t("Introduction or idea edited"), view.versions[0]?.version ?? 0));
      setEditing(null);
    });

  // Parts nothing is recorded for are gathered in one place, each with a way to fill it.
  const missing = doc.sections.flatMap((s) => s.blocks.filter((b) => !b.statements.length));
  const filled = doc.sections.flatMap((s) => s.blocks).length - missing.length;
  if (deck) return <PitchDeck startupId={startupId} doc={doc} introduction={introduction} onBack={() => setDeck(false)} onWrite={() => onOpen("launch")} />;

  return (
    <>
    {!old && records.product && <Still product={records.product} onImage={setStill} />}
    <BlueprintPaper doc={doc} introduction={introduction} records={old ? {} : records} still={still} on={old ? old.created_at : null} />
    <article className="space-y-5 print:hidden">
      {error && <Notice tone="error">{error}</Notice>}
      {old && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-forge-md border border-forge-notsure/70 px-4 py-2 text-forge-2 print:hidden">
          <span>{t("You are reading version")} {old.version}, {shortDate(old.created_at.slice(0, 10))}. {(view.changed || view.versions[0]?.version !== old.version) && <strong>{t("Your records have changed since. Its figures, warnings and advice are from that day, not today.")}</strong>}</span>
          <button type="button" className={LINK} onClick={() => setOld(null)}>{t("Back to the current Blueprint")}</button>
        </div>
      )}
      <header className="overflow-hidden rounded-forge-xl metal-panel">
        <VentureCover id={startupId} name={doc.name} className="h-16 w-full sm:h-20" />
        <div className="p-5 sm:p-8">
          <p className="text-forge-1 font-semibold text-forge-accent">{[t("Venture Blueprint"), doc.kind, doc.stage && t(doc.stage)].filter(Boolean).join(" · ")}</p>
          <h2 className="mt-1 text-forge-7 font-bold leading-tight tracking-tight text-forge-text">{doc.name}</h2>
          {editing ? (
            <div className="mt-4 max-w-3xl space-y-3">
              <label className="block text-forge-1 text-forge-text-secondary">{t("Name")}<input className={`${inputClass} mt-1`} value={editing.name} maxLength={200} onChange={(e) => setEditing({ ...editing, name: e.target.value })} /></label>
              <label className="block text-forge-1 text-forge-text-secondary">{t("What is it?")}<textarea className={`${inputClass} mt-1 min-h-[96px]`} value={editing.description} maxLength={5000} onChange={(e) => setEditing({ ...editing, description: e.target.value })} /></label>
              <label className="block text-forge-1 text-forge-text-secondary">{t("Introduction for your readers (optional)")}<textarea className={`${inputClass} mt-1 min-h-[96px]`} value={editing.introduction} maxLength={2000} onChange={(e) => setEditing({ ...editing, introduction: e.target.value })} /></label>
              <div className="flex gap-2">
                <button type="button" className={primaryButton} disabled={busy || !editing.name.trim() || editing.description.trim().length < 10} onClick={() => void saveEdit()}>{t("Save")}</button>
                <button type="button" className={quietButton} onClick={() => setEditing(null)}>{t("Cancel")}</button>
              </div>
            </div>
          ) : (
            <>
              <p className="mt-2 max-w-3xl whitespace-pre-line text-forge-3 text-forge-text-secondary">{introduction || doc.description}</p>
              {!old && (
                <div className="mt-5 flex flex-wrap items-center gap-2 print:hidden">
                  <button type="button" className={primaryButton} onClick={() => window.print()}>{t("Print or save as PDF")}</button>
                  {doc.deck && <button type="button" className={quietButton} onClick={() => setDeck(true)}>{t("Pitch deck")}</button>}
                  {canWrite && <button type="button" className={quietButton} disabled={busy} onClick={() => void suggest()}>{t(busy ? "Working…" : "Suggest improvements")}</button>}
                  <button type="button" className={quietButton} onClick={() => downloadText(`${doc.name.replace(/\W+/g, "-")}-blueprint.md`, toMarkdown(doc, introduction, t), "text/markdown")}>{t("Download as text")}</button>
                  {canWrite && <button type="button" className={quietButton} onClick={() => setEditing({ name: doc.name, description: doc.description, introduction })}>{t("Edit")}</button>}
                </div>
              )}
            </>
          )}
        </div>
      </header>

      {doc.position && (
        <section aria-label={t("Summary")} className="space-y-5">
          <ExecutiveSummary doc={doc} position={doc.position} basis={basis} onOpen={old ? undefined : onOpen} />
          {!old && <Designs records={records} still={still} onOpen={onOpen} />}
          {doc.figures && <Money figures={doc.figures} />}
        </section>
      )}
      {!doc.position && doc.figures && <Money figures={doc.figures} />}

      {!old && missing.length > 0 && (
        <section aria-label={t("Still missing")} className="rounded-forge-lg metal-panel p-5 print:hidden">
          <p className="text-forge-2 font-semibold text-forge-text">{filled} {t("parts are filled in")} · {missing.length} {t("still missing")}</p>
          <div aria-hidden="true" className="mt-2 h-1.5 overflow-hidden rounded-full bg-forge-text/[.1]"><div className="h-full rounded-full bg-[var(--chart-1)]" style={{ width: `${(filled / (filled + missing.length)) * 100}%` }} /></div>
          <ul className="mt-3 grid gap-x-6 gap-y-2 sm:grid-cols-2">
            {missing.map((b) => (
              <li key={b.title} className="flex items-center justify-between gap-3 text-forge-1">
                <span className="text-forge-text-secondary"><strong className="text-forge-text">{t(b.title)}.</strong> {t(b.empty)}</span>
                {b.tab && <OpenLink startupId={startupId} assessmentId={view.assessment_id} to={b.tab} onOpen={onOpen}>{t("Add")}</OpenLink>}
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className="grid items-start gap-6 lg:grid-cols-[13rem_minmax(0,1fr)]">
        <aside className="space-y-5 lg:sticky lg:top-20 print:hidden">
          <nav aria-label={t("Contents")}>
            <ol className="flex flex-wrap gap-x-4 text-forge-1 lg:block">
              {doc.sections.map((x, i) => (
                <li key={x.id}><a href={`#blueprint-${x.id}`} onClick={() => setUnfolded((u) => (u.includes(x.id) ? u : [...u, x.id]))} className="flex min-h-[40px] items-center gap-3 rounded-forge-sm text-forge-text-secondary hover:text-forge-text"><span aria-hidden="true" className="text-forge-accent">{i + 1}</span>{t(x.title)}</a></li>
              ))}
            </ol>
          </nav>
          <div className="hidden lg:block">
            <p className="mb-1 text-forge-1 font-semibold text-forge-text">{t("What it rests on")}</p>
            <ul className="space-y-1">{BASES.filter((b) => basis[b]).map((b) => <li key={b}><BasisTag basis={b} count={basis[b]} /></li>)}</ul>
          </div>
        </aside>
        <div className="min-w-0 space-y-4">
          {doc.sections.map((section, i) => (
            <section key={section.id} id={`blueprint-${section.id}`} className="scroll-mt-20 rounded-forge-lg metal-panel p-5 sm:p-8">
              <h3 className="flex items-center text-forge-5 font-bold tracking-tight text-forge-text">
                <span aria-hidden="true" className="mr-3 text-forge-accent">{i + 1}</span>
                <span className="hidden print:inline">{t(section.title)}</span>
                <button type="button" aria-expanded={unfolded.includes(section.id)} className="flex min-h-[44px] flex-1 items-center justify-between gap-3 text-left font-bold print:hidden" onClick={() => setUnfolded((u) => (u.includes(section.id) ? u.filter((x) => x !== section.id) : [...u, section.id]))}>
                  {t(section.title)} <span aria-hidden="true" className="text-forge-accent">{unfolded.includes(section.id) ? "−" : "+"}</span>
                </button>
              </h3>
              {!unfolded.includes(section.id) && <p className="line-clamp-1 text-forge-1 text-forge-text-secondary print:hidden">{section.blocks.find((b) => b.statements.length)?.statements[0].text ?? t("Nothing recorded yet")}</p>}
              <div className={unfolded.includes(section.id) ? "mt-4" : "hidden print:mt-4 print:block"}>
              {section.id === "next" && (doc.roadmap?.length ? <div className="mb-6"><Roadmap stages={doc.roadmap} /></div> : <Milestones doc={doc} />)}
              {section.blocks.map((b) => (
                <Block
                  key={b.title}
                  block={b}
                  onOpen={old ? undefined : onOpen}
                  action={b.tab && !old && <OpenLink startupId={startupId} assessmentId={view.assessment_id} to={b.tab} onOpen={onOpen}>{t(b.statements.length ? "Open" : "Add")}</OpenLink>}
                />
              ))}
              </div>
            </section>
          ))}
          {!old && (
            <section aria-label={t("Saved versions")} className="rounded-forge-lg metal-panel p-5 print:hidden">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-forge-2 text-forge-text-secondary">
                  {view.versions.length === 0 ? t("Save a version to keep the Blueprint as it stands today.")
                    : view.changed ? `${t("Your records have changed since version")} ${view.versions[0].version}.` : `${t("Saved as version")} ${view.versions[0].version}.`}
                </p>
                {canWrite && <button type="button" className={quietButton} disabled={busy || !view.changed} onClick={() => void saveVersion(introduction, "")}>{t("Save this version")}</button>}
              </div>
              {view.versions.length > 0 && (
                <details className="mt-2 text-forge-1">
                  <summary className="min-h-[36px] cursor-pointer py-1 text-forge-text-secondary">{t("Earlier versions")}</summary>
                  <ul>
                    {view.versions.map((v) => (
                      <li key={v.version} className="flex flex-wrap items-center justify-between gap-x-4 border-t border-forge-text/10">
                        <span className="text-forge-text-secondary">{t("Version")} {v.version} · {shortDate(v.created_at.slice(0, 10))} · {t(v.summary)}</span>
                        <button type="button" className={LINK} onClick={() => void attempt(async () => { setOld(await api.getBlueprintVersion(startupId, v.version)); window.scrollTo({ top: 0 }); })}>{t("Read")}</button>
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </section>
          )}
        </div>
      </div>
    </article>
    </>
  );
}
