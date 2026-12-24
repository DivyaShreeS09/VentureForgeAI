import { useLanguage } from "../../context/LanguageContext";
import type { VentureGuide } from "../../types/api";
import type { Capability, RunInfo, RunStep, ToolRecord } from "../../types/assistant";

export const TOOL_LABELS: Record<string, string> = {
  monthly_revenue_scenario: "Revenue scenario",
  launch_feasibility: "Launch feasibility",
  money_statement: "Money worked out",
  break_even: "Break-even",
  venture_analysis_summary: "Saved analysis",
  recall_memory: "Memory lookup",
  suggest_assumption: "Assumption noted",
  forget_fact: "Forget an item",
  plan_finances: "Finance plan",
  what_if: "What-if",
  saved_plans: "Saved plans",
  area_evidence: "Area evidence",
  search_publications: "Publications",
  design_layout: "Space layout",
  design_product: "Product concept",
  design_software: "Software concept",
  edit_design: "Design change",
  saved_design: "Saved design",
  execution_overview: "Launch plan",
  edit_execution: "Launch plan change",
  draft_strategy: "Strategy draft",
  network_overview: "Network",
  network_matches: "Network matches",
};

/** A readable name for a tool; unknown tools are shown in plain words, never as identifiers. */
export const toolLabel = (name: string): string => {
  const words = TOOL_LABELS[name] ?? name.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
};

const STEP_LABELS: Record<string, string> = {
  understand: "Read your message",
  adapt: "Checked what changed",
  plan: "Chose what to use",
  memory: "Held a change for you",
  present: "Wrote the answer",
  validate: "Checked the figures",
  persist: "Saved",
  error: "Stopped",
  interrupted: "Interrupted",
};

export function stepLabel(step: Pick<RunStep, "name">): string {
  if (step.name.startsWith("tool:")) {
    const tool = step.name.slice(5);
    return `Ran ${toolLabel(tool)}`;
  }
  return STEP_LABELS[step.name] ?? step.name;
}

/** What is happening right now, from the latest streamed step. */
export function progressLabel(steps: RunStep[]): string {
  const last = steps[steps.length - 1];
  if (!last) return "Reading your message…";
  const next: Record<string, string> = {
    understand: "Choosing what to use…",
    adapt: "Choosing what to use…",
    plan: "Working on your answer…",
    present: "Writing…",
  };
  return next[last.name] ?? (last.name.startsWith("tool:") ? "Writing…" : "Working…");
}

/** Checks that found something the user should know. Always visible, never tucked away. */
export function RunNotes({ notes }: { notes: string[] }) {
  const { t } = useLanguage();
  if (notes.length === 0) return null;
  return (
    <ul className="mt-3 space-y-1" aria-label={t("Checks")}>
      {notes.map((note) => (
        <li key={note} className="border-l-2 border-forge-notsure px-3 py-1 text-forge-2 text-forge-text-secondary">
          <span className="font-medium text-forge-text">{t("Check")}: </span>
          {note}
        </li>
      ))}
    </ul>
  );
}

/** The sources, calculations and steps behind one answer, collapsed by default. */
export function RunDetails({ run, tools }: { run?: RunInfo | null; tools: ToolRecord[] }) {
  const { t } = useLanguage();
  const used = tools.filter((r) => r.status !== "needs_approval");
  if (!run?.steps.length && used.length === 0) return null;
  return (
    <details className="min-w-0 open:basis-full">
      <summary className="min-h-[36px] cursor-pointer py-2 hover:text-forge-text">{t("How this was answered")}</summary>
      {used.map((r) => (
        <div key={r.call_id} className="mb-3 border-l-2 border-forge-accent/50 pl-3">
          <p className="font-semibold text-forge-text-secondary">{t(toolLabel(r.name))}</p>
          {r.status === "ok" && <p className="whitespace-pre-wrap">{r.summary}</p>}
          {r.status === "error" && <p>{t("This step did not finish, so nothing from it was used.")}</p>}
          {r.status === "declined" && <p>{t("Declined")}</p>}
          {r.status === "ok" && r.evidence.length > 0 && <p>{t("Source")}: {r.evidence.join("; ")}</p>}
        </div>
      ))}
      {!!run?.steps.length && (
        <ol className="space-y-1 border-l border-forge-text/12 pl-3">
          {run.steps.map((step, index) => (
            <li key={`${step.name}-${index}`}>
              <span className="text-forge-text-secondary">{t(stepLabel(step))}</span>
              {step.detail && step.status !== "error" ? <span>: {step.detail}</span> : null}
              {step.status === "error" ? <span> ({t("did not finish")})</span> : null}
            </li>
          ))}
        </ol>
      )}
    </details>
  );
}

/** What the assistant can and cannot do today, so nothing is promised that is not built. */
const STARTERS: Record<string, string> = {
  strategy: "What should I do first?",
  finance: "Is my budget enough?",
  research: "Find competitors near my location.",
  design: "Design the layout for my space.",
  network: "Who could mentor me?",
  execution: "Make a launch checklist.",
};

/** The capability that serves each priority a founder can name. */
const SERVES: Record<string, string> = {
  find_idea: "strategy", understand_market: "research", evaluate_costs: "finance", design: "design",
  build: "design", find_partners: "network", launch: "execution", grow: "strategy",
};

/** The examples as they apply to this venture: no "near me" for one that is only online. */
function startersFor(guide: VentureGuide | null): Record<string, string> {
  const fits = guide?.workspaces ?? [];
  if (!fits.length) return STARTERS;
  return {
    ...STARTERS,
    ...(guide?.discovery?.has_idea === false && { strategy: "Suggest ideas that fit my budget and skills." }),
    ...(!fits.includes("location") && { research: "What does research say about my customers?" }),
    ...(!fits.includes("space") && { design: fits.includes("product") ? "Design my product." : fits.includes("software") ? "Design the screens of my app." : "What would I need to design first?" }),
  };
}

/** What the assistant can do, as a grid of examples. Choosing one sends that example. The
 * founder's own priorities come first. */
export function CapabilityList({ capabilities, guide = null, onPick }: { capabilities: Capability[]; guide?: VentureGuide | null; onPick?: (prompt: string) => void }) {
  const { t } = useLanguage();
  const starters = startersFor(guide);
  const wanted = (guide?.discovery?.priorities ?? []).map((p) => SERVES[p]);
  const rank = (c: Capability) => (wanted.includes(c.key) ? wanted.indexOf(c.key) : wanted.length);
  if (capabilities.length === 0) return null;
  const built = capabilities.filter((c) => c.available).sort((a, b) => rank(a) - rank(b));
  const planned = capabilities.filter((c) => !c.available);
  return (
    <div className="mx-auto mt-4 max-w-3xl text-left text-forge-1 text-forge-text-tertiary">
      <p className="font-medium text-forge-text-secondary">{t("I can help with")}:</p>
      <ul className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {built.map((c) => (
          <li key={c.key}>
            <button
              type="button"
              disabled={!onPick || !starters[c.key]}
              title={starters[c.key] ? `${t("Ask")}: ${t(starters[c.key])}` : undefined}
              onClick={() => onPick?.(t(starters[c.key]))}
              className="h-full w-full rounded-forge-md metal-panel px-4 py-3 text-left hover:border-forge-accent disabled:cursor-default disabled:hover:border-forge-text/[.12]"
            >
              <span className="block font-semibold text-forge-accent">{t(c.title)}</span>
              {starters[c.key] && <span className="mt-1 block text-forge-3 text-forge-text">{t(starters[c.key])}</span>}
              <span className="mt-1 line-clamp-2">{c.summary}</span>
            </button>
          </li>
        ))}
      </ul>
      {planned.length > 0 && (
        <p className="mt-2">
          <span className="font-medium text-forge-text-secondary">{t("Not built yet")}:</span>{" "}
          {planned.map((c) => t(c.title)).join(", ")}.
        </p>
      )}
    </div>
  );
}
