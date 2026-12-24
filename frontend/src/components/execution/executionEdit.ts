import type { CollectionName, ExecutionDoc, Row } from "../../types/execution";

type Kind = "text" | "number" | "date" | "list";
interface FieldSpec { key: string; label: string; kind?: Kind; options?: string[]; wide?: boolean }
interface Section { title: string; single: string; hint?: string; stem: string; fields: FieldSpec[]; defaults: Row }

const STATUS = ["todo", "doing", "blocked", "done"];
const LEVEL = ["1", "2", "3", "4", "5"];

/** What each part of the execution record asks for. The server validates every field again. */
export const SECTIONS: Record<CollectionName, Section> = {
  tasks: { title: "Tasks", single: "task", stem: "task", defaults: { title: "New task", detail: "", status: "todo", priority: "medium", due: null, assignee: "", milestone: null, depends_on: [], evidence: "" }, fields: [
    { key: "title", label: "Task" }, { key: "status", label: "Status", options: STATUS }, { key: "priority", label: "Priority", options: ["low", "medium", "high"] },
    { key: "due", label: "Due", kind: "date" }, { key: "assignee", label: "Assignee" }, { key: "milestone", label: "Milestone id" },
    { key: "depends_on", label: "Depends on (ids, comma separated)", kind: "list" }, { key: "evidence", label: "Completion evidence", wide: true } ] },
  milestones: { title: "Milestones", single: "milestone", stem: "milestone", defaults: { title: "New milestone", detail: "", due: null }, fields: [
    { key: "title", label: "Milestone" }, { key: "due", label: "Due", kind: "date" }, { key: "detail", label: "Detail", wide: true } ] },
  risks: { title: "Risks", single: "risk", stem: "risk", hint: "Likelihood and impact are your own ratings from 1 to 5. They are not probabilities.", defaults: { description: "New risk", category: "other", likelihood: 3, impact: 3, mitigation: "", owner: "", review_on: null, status: "open", evidence: "" }, fields: [
    { key: "description", label: "Risk", wide: true }, { key: "category", label: "Category", options: ["market", "financial", "operational", "legal", "people", "technical", "other"] },
    { key: "likelihood", label: "Likelihood (1-5)", kind: "number", options: LEVEL }, { key: "impact", label: "Impact (1-5)", kind: "number", options: LEVEL },
    { key: "status", label: "Status", options: ["open", "mitigating", "accepted", "closed"] }, { key: "owner", label: "Responsible" }, { key: "review_on", label: "Review on", kind: "date" },
    { key: "mitigation", label: "Mitigation", wide: true }, { key: "evidence", label: "Supporting evidence", wide: true } ] },
  actuals: { title: "Actual results", single: "month", stem: "actual", hint: "Real figures you enter for each operating month (1 is the first month you traded). They are compared with your saved finance plan, never mixed into it.", defaults: { month: 1, revenue: 0, expenses: 0, customers: null, note: "" }, fields: [
    { key: "month", label: "Operating month", kind: "number" }, { key: "revenue", label: "Revenue", kind: "number" }, { key: "expenses", label: "Expenses", kind: "number" },
    { key: "customers", label: "Customers", kind: "number" }, { key: "note", label: "Note", wide: true } ] },
  feedback: { title: "Customer feedback", single: "feedback", stem: "feedback", defaults: { on: new Date().toISOString().slice(0, 10), source: "", text: "What the customer said", sentiment: "neutral" }, fields: [
    { key: "on", label: "Date", kind: "date" }, { key: "source", label: "From" }, { key: "sentiment", label: "Sentiment", options: ["positive", "neutral", "negative"] }, { key: "text", label: "Feedback", wide: true } ] },
  experiments: { title: "Growth experiments", single: "experiment", stem: "experiment", defaults: { hypothesis: "We believe that…", metric: "", started_on: null, ended_on: null, status: "planned", result: "", decision: "" }, fields: [
    { key: "hypothesis", label: "Hypothesis", wide: true }, { key: "metric", label: "Metric" }, { key: "status", label: "Status", options: ["planned", "running", "finished", "abandoned"] },
    { key: "started_on", label: "Started", kind: "date" }, { key: "ended_on", label: "Ended", kind: "date" }, { key: "decision", label: "Decision", options: ["", "adopt", "change", "drop"] }, { key: "result", label: "Result", wide: true } ] },
  decisions: { title: "Decisions", single: "decision", stem: "decision", defaults: { on: new Date().toISOString().slice(0, 10), decision: "What was decided", reason: "" }, fields: [
    { key: "on", label: "Date", kind: "date" }, { key: "decision", label: "Decision", wide: true }, { key: "reason", label: "Why", wide: true } ] },
  reviews: { title: "Reviews", single: "review", stem: "review", defaults: { on: new Date().toISOString().slice(0, 10), kind: "weekly", notes: "" }, fields: [
    { key: "on", label: "Date", kind: "date" }, { key: "kind", label: "Kind", options: ["weekly", "milestone", "business"] }, { key: "notes", label: "Notes", wide: true } ] },
  legal: { title: "Legal and regulatory pointers", single: "pointer", stem: "legal", hint: "Places to check a requirement, not statements of what it is. Read the official source yourself, enter the date you checked it, and ask a qualified professional before relying on it.", defaults: { topic: "Topic", jurisdiction: "India", source_name: "", source_url: "", checked_on: null, note: "" }, fields: [
    { key: "topic", label: "Topic" }, { key: "jurisdiction", label: "Jurisdiction" }, { key: "source_name", label: "Official source" }, { key: "source_url", label: "Source link (https)" },
    { key: "checked_on", label: "Date you checked it", kind: "date" }, { key: "note", label: "Note", wide: true } ] },
};

export const PITCH = [
  { key: "problem", label: "Problem" }, { key: "solution", label: "Solution" }, { key: "target_market", label: "Target market" },
  { key: "business_model", label: "Business model" }, { key: "financial_assumptions", label: "Financial assumptions" }, { key: "differentiation", label: "Competitive differentiation" },
  { key: "progress", label: "Execution progress" }, { key: "team", label: "Team" }, { key: "funding_ask", label: "Funding requirements" }, { key: "evidence", label: "Supporting evidence" },
];

export function blank(): ExecutionDoc;
export function blank(name: CollectionName, doc: ExecutionDoc): Row;
export function blank(name?: CollectionName, doc?: ExecutionDoc): ExecutionDoc | Row {
  if (!name || !doc) return { tasks: [], milestones: [], risks: [], actuals: [], feedback: [], experiments: [], decisions: [], reviews: [], legal: [], pitch: {} };
  const taken = new Set(doc[name].map((r) => r.id));
  let n = 1;
  while (taken.has(`${SECTIONS[name].stem}-${n}`)) n += 1;
  return { id: `${SECTIONS[name].stem}-${n}`, ...SECTIONS[name].defaults };
}

export function setCell(doc: ExecutionDoc, name: CollectionName, index: number, key: string, raw: string, kind: Kind = "text"): ExecutionDoc {
  const value = kind === "number" ? (raw === "" ? null : Number(raw)) : kind === "list" ? raw.split(",").map((x) => x.trim()).filter(Boolean) : raw === "" && (kind === "date" || key === "milestone") ? null : raw;
  return { ...doc, [name]: doc[name].map((r, i) => (i === index ? { ...r, [key]: value } : r)) };
}

/** Removing a task also drops it from other tasks' dependencies, so no link is left dangling. */
export function removeRow(doc: ExecutionDoc, name: CollectionName, index: number): ExecutionDoc {
  const id = doc[name][index]?.id;
  const next = { ...doc, [name]: doc[name].filter((_, i) => i !== index) };
  if (name === "tasks") next.tasks = next.tasks.map((t) => ({ ...t, depends_on: (t.depends_on as string[]).filter((d) => d !== id) }));
  if (name === "milestones") next.tasks = next.tasks.map((t) => (t.milestone === id ? { ...t, milestone: null } : t));
  return next;
}

export function pitchMarkdown(pitch: Record<string, string>): string {
  const parts = PITCH.filter((p) => pitch[p.key]?.trim()).map((p) => `## ${p.label}\n\n${pitch[p.key].trim()}\n`);
  return `# Pitch\n\n${parts.join("\n") || "Nothing has been written yet.\n"}`;
}
