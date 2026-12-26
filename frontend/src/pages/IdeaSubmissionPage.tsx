import { Suspense, lazy, useEffect, useState, type ReactNode } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { setCurrentVenture } from "../app/currentVenture";
import { PLACES } from "../app/places";
import { useDiscoveryProgress } from "../app/discoveryProgress";
import { Constellation } from "../components/discovery/Constellation";
import { AutosavedIndicator } from "../components/shared/AutosavedIndicator";
import { inputClass, quietButton } from "../components/planning/ui";
import { useLanguage } from "../context/LanguageContext";
import * as q from "../discovery/questions";
import { useDraft } from "../discovery/useDraft";
import { useMotionTier } from "../motion/transitions";
import { Button, ChoiceCard } from "../primitives";
import { createStartup, getStartup, understandIdea, updateStartup } from "../services/api";
import type { Budget, Discovery, Understanding } from "../types/api";

const PlacesMap = lazy(() => import("../components/planning/PlacesMap"));
const REVIEW = q.QUESTIONS.length;
const FIELDS: (keyof Discovery)[][] = [
  ["venture_type", "venture_types", "venture_type_other"], ["stage"], ["customers", "customers_other"],
  ["operating", "operating_other", "location_need", "locations", "coverage", "coverage_other"],
  ["budget", "resources", "resources_other"], ["priorities", "priorities_other"], ["goals", "goals_other"],
];
const STANDING = { confirmed: "You confirmed this", preference: "What you would like", assumption: "To be tested", open: "Still open" } as const;

function Choices({ label, hint, options, value, onPick, multi = false, dense = false }: {
  label: string; hint?: string; options: readonly q.Option[]; value: string | string[] | null; onPick: (code: string) => void; multi?: boolean; dense?: boolean;
}) {
  const { t } = useLanguage();
  return (
    <div role={multi ? "group" : "radiogroup"} aria-label={t(label)}>
      <p className="mb-3 text-forge-2 text-forge-text-secondary">
        {hint && <span className="font-semibold text-forge-text">{t(hint)} </span>}
        {t(multi ? "Choose any that apply." : "Choose one.")}
      </p>
      <div className={`grid gap-2.5 sm:grid-cols-2 ${dense || options.length > 6 ? "lg:grid-cols-3" : ""}`}>
        {options.map(([code, text, icon]) => (
          <ChoiceCard key={code} label={t(text)} icon={icon} mode={multi ? "multi" : "single"} selected={multi ? (value as string[]).includes(code) : value === code} onSelect={() => onPick(code)} />
        ))}
      </div>
    </div>
  );
}

function Words({ label, value, onChange, placeholder }: { label: string; value: string; onChange: (v: string) => void; placeholder?: string }) {
  const { t } = useLanguage();
  return (
    <label className="block text-forge-1 text-forge-text-secondary">
      {t(label)}
      <input className={`${inputClass} mt-1 text-forge-2`} value={value} maxLength={200} placeholder={placeholder && t(placeholder)} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

function Places({ answers, set }: { answers: Discovery; set: (patch: Partial<Discovery>) => void }) {
  const { t } = useLanguage();
  const [mapOpen, setMapOpen] = useState(false);
  const several = answers.location_need === "comparing";
  const shown = answers.locations.length ? answers.locations.slice(0, several ? 4 : 1) : [{ label: "" }];
  const put = (i: number, place: Discovery["locations"][number]) => set({ locations: shown.map((p, n) => (n === i ? place : p)) });
  return (
    <div className="space-y-3">
      {shown.map((place, i) => (
        <div key={i} className="flex items-end gap-2">
          <div className="flex-1"><Words label={several ? `${t("Place")} ${i + 1}` : "Place (optional)"} placeholder="City, locality, address or PIN code" value={place.label} onChange={(label) => put(i, { label })} /></div>
          {several && shown.length > 1 && <button type="button" className={quietButton} aria-label={`${t("Remove")} ${place.label || i + 1}`} onClick={() => set({ locations: shown.filter((_, n) => n !== i) })}>{t("Remove")}</button>}
        </div>
      ))}
      <div className="flex flex-wrap gap-2">
        {several && shown.length < 4 && <button type="button" className={quietButton} onClick={() => set({ locations: [...shown, { label: "" }] })}>{t("Add another place")}</button>}
        <button type="button" className={quietButton} aria-expanded={mapOpen} onClick={() => setMapOpen(!mapOpen)}>{t(mapOpen ? "Close the map" : "Choose on the map")}</button>
      </div>
      {mapOpen && (
        <Suspense fallback={<p>{t("Loading…")}</p>}>
          <p className="text-forge-1 text-forge-text-secondary">{t("Press the map where you mean. You can rename the place above.")}</p>
          <PlacesMap areas={[]} onPoint={(lat, lon) => {
            const at = { label: `${t("Point on the map")} (${lat.toFixed(4)}, ${lon.toFixed(4)})`, lat, lon };
            const empty = shown.findIndex((p) => !p.label.trim());
            put(empty >= 0 ? empty : shown.length - 1, at);
          }} />
        </Suspense>
      )}
    </div>
  );
}

function BudgetChoice({ value, onChange }: { value: Budget | null; onChange: (b: Budget | null) => void }) {
  const { t } = useLanguage();
  const [picked, setPicked] = useState("INR");
  const currency = value?.currency ?? picked;
  const bounds = q.BUDGET_BOUNDS[currency] ?? q.BUDGET_BOUNDS.INR;
  const ranges: [string, Budget][] = bounds.map((minimum, i) => [`range-${i}`, { kind: "range", currency, minimum, maximum: bounds[i + 1] ?? null }]);
  const choices: [string, Budget, string][] = [
    ["none", { kind: "none", currency }, "No initial budget: exploring free options"],
    ...ranges.map(([id, b]): [string, Budget, string] => [id, b, q.budgetWords(b)]),
    ["amount", { kind: "amount", currency, minimum: 0, maximum: 0 }, "Enter a specific amount"],
    ["flexible", { kind: "flexible", currency }, "Flexible: depends on feasibility"],
    ["unsure", { kind: "unsure", currency }, "Not sure: help me estimate"],
  ];
  const chosen = choices.find(([, b]) => b.kind === value?.kind && (b.kind !== "range" || b.minimum === value.minimum))?.[0] ?? null;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-forge-2 text-forge-text-secondary"><span className="font-semibold text-forge-text">{t("Estimated startup budget.")}</span> {t("The most you expect to spend to start.")}</p>
        <label className="flex items-center gap-2 text-forge-1 text-forge-text-secondary">{t("Currency")}
          <select className={`${inputClass} w-auto`} value={currency} onChange={(e) => {
            // Bounds in one currency mean nothing in another, so a chosen range is asked again.
            setPicked(e.target.value);
            if (value) onChange(value.kind === "range" || value.kind === "amount" ? null : { ...value, currency: e.target.value });
          }}>
            {Object.keys(q.BUDGET_BOUNDS).map((c) => <option key={c} value={c}>{`${q.SYMBOL[c]} ${c}`}</option>)}
          </select>
        </label>
      </div>
      <div role="radiogroup" aria-label={t("Estimated startup budget")} className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
        {choices.map(([id, b, text]) => <ChoiceCard key={id} label={t(text)} selected={chosen === id} onSelect={() => onChange(b)} />)}
      </div>
      {value?.kind === "amount" && (
        <label className="block max-w-xs text-forge-1 text-forge-text-secondary">{`${t("Amount")} (${q.SYMBOL[currency]})`}
          <input type="number" min={1} inputMode="numeric" className={`${inputClass} mt-1`} value={value.minimum || ""} onChange={(e) => { const n = Math.max(0, Number(e.target.value)); onChange({ ...value, minimum: n, maximum: n }); }} />
        </label>
      )}
    </div>
  );
}

/** Seven steps that build a picture of any venture, then a summary to correct before it is used.
 * The same page opens a saved venture's answers again. */
export function IdeaSubmissionPage() {
  const { startupId } = useParams();
  const navigate = useNavigate();
  const { t } = useLanguage();
  const { draft, resumed, change, clear } = useDraft(startupId);
  const { answers } = draft;
  const answered = (step: number) => FIELDS[step].some((f) => { const v = answers[f]; return Array.isArray(v) ? v.length > 0 : Boolean(v); });
  const firstOpen = () => { const i = FIELDS.findIndex((_, n) => !answered(n)); return i < 0 ? REVIEW : i; };
  const [step, setStep] = useState(() => (startupId ? REVIEW : resumed ? firstOpen() : 0));
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [reading, setReading] = useState<Understanding | null | "loading">(null);
  const transition = useMotionTier("scene");
  useDiscoveryProgress((step + 1) / (REVIEW + 1));

  const set = (patch: Partial<Discovery>) => { setError(null); change((d) => ({ ...d, answers: { ...d.answers, ...patch } })); };
  const toggle = (field: q.ListField) => (code: string) => set({ [field]: q.toggled(answers[field], code) });

  // A saved venture opens with its own answers unless there is an unfinished edit here.
  useEffect(() => {
    if (!startupId || resumed) return;
    getStartup(startupId).then((s) => {
      const saved = q.fromEvidence(s.market_evidence);
      change({ name: s.name, description: saved.has_idea ? s.description : "", answers: saved });
    }, (e: Error) => setError(e.message));
  }, [startupId]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { window.scrollTo(0, 0); }, [step]);

  const description = q.descriptionOf(draft);
  useEffect(() => {
    if (step !== REVIEW) return;
    let current = true;
    setReading("loading");
    const wait = window.setTimeout(() => {
      understandIdea(description, q.clean(draft)).then((r) => current && setReading(r), () => current && setReading(null));
    }, 800);
    return () => { current = false; window.clearTimeout(wait); };
  }, [step, description, answers]); // eslint-disable-line react-hooks/exhaustive-deps

  async function send() {
    setBusy(true);
    setError(null);
    const discovery = q.clean(draft);
    const name = draft.name.trim() || t("My venture");
    try {
      if (startupId) {
        await updateStartup(startupId, name, description, discovery);
        clear();
        navigate(`/ventures/${startupId}/plan?tab=blueprint`);
      } else {
        const startup = await createStartup({ name, description, funding_answers: {}, market_evidence: { discovery } });
        setCurrentVenture(startup);
        clear();
        navigate(`/startups/${startup.id}/status`);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : t("Could not submit this venture for analysis."));
      setBusy(false);
    }
  }

  // An answer opened from the summary goes straight back to it.
  const onward = () => { setStep(editing ? REVIEW : step + 1); setEditing(false); };
  function next() {
    const words = draft.description.trim().length;
    if (step === 0 && words > 0 && words < q.MIN_DESCRIPTION) return setError(t("Say a little more, or leave the description empty."));
    if (step === 4 && answers.budget?.kind === "amount" && !answers.budget.minimum) return setError(t("Enter the amount, or choose another answer."));
    setError(null);
    if (step === REVIEW) void send();
    else onward();
  }
  function skip() {
    set(Object.fromEntries(FIELDS[step].map((f) => [f, q.EMPTY.answers[f]])));
    onward();
  }

  const other = (field: "customers" | "operating" | "resources" | "priorities" | "goals") =>
    answers[field].includes("other") && <Words label="Tell me in a few words (optional)" value={answers[`${field}_other`]} onChange={(v) => set({ [`${field}_other`]: v })} />;

  const screens: ReactNode[] = [
    <>
      <Choices label={q.QUESTIONS[0]} options={q.TYPE_CHOICES} value={answers.venture_type} onPick={(code) => set({ venture_type: code, venture_types: code === "combination" ? answers.venture_types : [] })} />
      {answers.venture_type === "combination" && <Choices label="Which types does it combine?" hint="Which types does it combine?" multi dense options={q.VENTURE_TYPES} value={answers.venture_types} onPick={(code) => set({ venture_types: q.toggled(answers.venture_types, code) })} />}
      {answers.venture_type === "different" && <Words label="Tell me in a few words (optional)" value={answers.venture_type_other} onChange={(v) => set({ venture_type_other: v })} />}
      <label className="block text-forge-1 text-forge-text-secondary">{t("Already have an idea? Describe it in a sentence or two (optional)")}
        <textarea className={`${inputClass} mt-1 min-h-[76px] text-forge-2`} maxLength={2000} value={draft.description} placeholder={t("Any idea is welcome, however unusual.")} onChange={(e) => { setError(null); change((d) => ({ ...d, description: e.target.value })); }} />
      </label>
    </>,
    <Choices label={q.QUESTIONS[1]} options={q.STAGES} value={answers.stage} onPick={(stage) => set({ stage })} />,
    <><Choices label={q.QUESTIONS[2]} multi options={q.CUSTOMERS} value={answers.customers} onPick={toggle("customers")} />{other("customers")}</>,
    <>
      <Choices label={q.QUESTIONS[3]} multi options={q.ordered(q.OPERATING, answers)} value={answers.operating} onPick={toggle("operating")} />
      {other("operating")}
      {q.asksPlace(answers) && <Choices label="Where will it be?" hint="Where will it be?" dense options={q.LOCATION_NEEDS} value={answers.location_need} onPick={(location_need) => set({ location_need })} />}
      {q.asksPlace(answers) && (answers.location_need === "in_mind" || answers.location_need === "comparing") && <Places answers={answers} set={set} />}
      {q.asksCoverage(answers) && <Choices label="Which market will you reach?" hint="Which market will you reach?" dense options={q.COVERAGE} value={answers.coverage} onPick={(coverage) => set({ coverage })} />}
      {q.asksCoverage(answers) && answers.coverage === "specific" && <Words label="Which market? (optional)" value={answers.coverage_other} onChange={(v) => set({ coverage_other: v })} />}
    </>,
    <>
      <BudgetChoice value={answers.budget} onChange={(budget) => set({ budget })} />
      <Choices label="What do you already have?" hint="What do you already have?" multi options={q.RESOURCES} value={answers.resources} onPick={toggle("resources")} />
      {answers.resources.includes("investors") && <p className="text-forge-1 text-forge-text-secondary">{t("Knowing investors is noted as a contact. It is not counted as money you have.")}</p>}
      {other("resources")}
    </>,
    <><Choices label={q.QUESTIONS[5]} multi options={q.ordered(q.PRIORITIES, answers)} value={answers.priorities} onPick={toggle("priorities")} />{other("priorities")}</>,
    <><Choices label={q.QUESTIONS[6]} multi options={q.GOALS} value={answers.goals} onPick={toggle("goals")} />{other("goals")}</>,
  ];

  const estimate = typeof reading === "object" ? reading : null;
  const fits = estimate ? PLACES.filter((p) => estimate.workspaces.includes(p.id)) : [];
  const review = (
    <>
      <div className="grid gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <label className="block text-forge-1 text-forge-text-secondary">{t("Venture name")}
          <input className={`${inputClass} mt-1 text-forge-2`} maxLength={200} value={draft.name} placeholder={t("My venture")} onChange={(e) => change((d) => ({ ...d, name: e.target.value }))} />
        </label>
        <label className="block text-forge-1 text-forge-text-secondary">{t("Description")}
          <textarea className={`${inputClass} mt-1 min-h-[76px] text-forge-2`} maxLength={2000} value={draft.description} placeholder={description} onChange={(e) => change((d) => ({ ...d, description: e.target.value }))} />
        </label>
      </div>
      <dl className="grid gap-x-8 md:grid-cols-2">
        {q.rows(q.clean(draft)).map((r) => (
          <div key={r.label} className="flex items-start justify-between gap-3 border-t border-forge-text/10 py-2.5">
            <div className="min-w-0">
              <dt className="text-forge-1 text-forge-text-tertiary">{t(r.label)} · <span className={r.standing === "open" || r.standing === "assumption" ? "text-forge-notsure" : r.standing === "confirmed" ? "text-forge-confirmed" : "text-forge-accent"}>{t(STANDING[r.standing])}</span></dt>
              <dd className="mt-0.5 break-words text-forge-2 text-forge-text">{r.values.length ? r.values.map((v) => t(v)).join(", ") : t("Not decided yet")}</dd>
            </div>
            <button type="button" aria-label={`${t("Edit")}: ${t(r.label)}`} className="min-h-[44px] shrink-0 text-forge-1 font-medium text-forge-accent underline-offset-4 hover:underline" onClick={() => { setEditing(true); setStep(r.step); }}>{t("Edit")}</button>
          </div>
        ))}
      </dl>
      <section aria-label={t("My reading of it")} aria-live="polite" className="rounded-forge-lg border border-forge-accent/40 bg-forge-accent-2/[.08] p-4 text-forge-2">
        <h2 className="font-semibold text-forge-text">{t("My reading of it")} <span className="text-forge-1 font-normal text-forge-text-secondary">· {t("An estimate. Correct the answers if it is wrong.")}</span></h2>
        {reading === "loading" ? <p className="mt-1 text-forge-text-secondary">{t("Reading your answers…")}</p>
          : estimate?.label ? (
            <>
              <p className="mt-1 text-forge-text">{estimate.label}</p>
              {estimate.reach && <p className="mt-1 text-forge-text-secondary">{t("First customers")}: {estimate.reach}</p>}
              <p className="mt-1 text-forge-text-secondary">{t("Workspaces that fit")}: {fits.map((p) => t(p.label)).join(", ")}. {t("The others stay open to you.")}</p>
            </>
          ) : <p className="mt-1 text-forge-text-secondary">{t("Too little is decided to say more. Every workspace stays open, and the assistant can help you explore options.")}</p>}
      </section>
    </>
  );

  return (
    <main className="flex min-h-[100dvh] w-full flex-col items-center px-4 pb-8 pt-20 font-forge-sans sm:px-8">
      <div className="mx-auto flex w-full max-w-5xl flex-col items-center">
        <p className="mb-2 text-forge-1 font-medium text-forge-text-secondary" aria-live="polite">
          {step === REVIEW ? t("Check your answers") : t("Question {step} of {total}", { step: step + 1, total: REVIEW })}
        </p>
        <Constellation total={REVIEW} reached={Math.min(step, REVIEW - 1)} />
        {resumed && step !== REVIEW && step > 0 && (
          <p className="-mt-3 mb-4 text-forge-1 text-forge-text-secondary">
            {t("Continuing your saved draft.")}{" "}
            <button type="button" className="underline underline-offset-4" onClick={() => { clear(); setStep(0); }}>{t("Start again")}</button>
          </p>
        )}
        <AnimatePresence mode="wait">
          <motion.div key={step} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={transition} className="metal-panel w-full space-y-5 rounded-[28px] px-4 py-6 sm:px-8 sm:py-7">
            <h1 className="text-forge-5 font-semibold leading-tight tracking-tight text-forge-text sm:text-forge-6">{t(step === REVIEW ? "Is this right?" : q.QUESTIONS[step])}</h1>
            {step === REVIEW ? review : screens[step]}
          </motion.div>
        </AnimatePresence>
        {error && <p role="alert" className="mt-4 text-forge-2 text-forge-risk">{error}</p>}
        <div className="mt-6 flex w-full items-center justify-between">
          <Button variant="ghost" onClick={() => { setError(null); setStep(step - 1); }} disabled={step === 0 || busy}>{t("Back")}</Button>
          <div className="flex items-center gap-3">
            {step !== REVIEW && <Button variant="ghost" onClick={skip}>{t("Skip")}</Button>}
            <Button variant="primary" onClick={next} disabled={busy}>
              {busy ? t("Submitting…") : step === REVIEW ? t(startupId ? "Save my answers" : "Create my blueprint") : t("Continue")}
            </Button>
          </div>
        </div>
        <AutosavedIndicator />
      </div>
    </main>
  );
}
