import type { ReactNode } from "react";
import { useLanguage } from "../../context/LanguageContext";
import type { BlueprintBlock, BlueprintDocument, FinanceResult } from "../../types/planning";
import type { DesignNeed } from "../../types/product";
import type { SoftwareDoc } from "../../types/software";
import { NEED_STATE } from "../design/SidePanels";
import { BASES, BasisTag } from "./BasisTag";
import { CashChart } from "./CashChart";
import { DesignPicture, customersOf, designsOf, risksOf, type DeckRecords } from "./DeckVisuals";
import { DemandLadder, MoneyBars } from "./Position";
import { UnitBreakdown, Workings } from "./Workings";
import { inr, shortDate } from "./ui";

const SOURCE = { quote: "Supplier quote", estimate: "Your estimate", user_entered: "Your figure" } as const;
/** Parts the first page, the money pages or the plan table already show in full. */
const ELSEWHERE = ["The idea", "Money", "What a sale leaves", "Things to buy or rent", "Needs attention", "Do next", "Held up", "Other ways to go about it", "Designs", "How it could start"];

/** `whole` keeps a short part, heading and all, on one page. */
function Part({ title, children, fresh, whole }: { title: string; children: ReactNode; fresh?: boolean; whole?: boolean }) {
  return (
    <section className={`mt-7 ${fresh ? "break-before-page !mt-0" : ""} ${whole ? "break-inside-avoid" : ""}`}>
      <h2 className="mb-3 break-after-avoid border-b-2 border-forge-accent pb-1.5 text-[17pt] font-bold tracking-tight">{title}</h2>
      {children}
    </section>
  );
}
const Head = ({ children }: { children: ReactNode }) => <h3 className="mb-1.5 break-after-avoid text-[11pt] font-bold">{children}</h3>;

function Costs({ title, lines, total }: { title: string; lines: NonNullable<FinanceResult["cost_lines"]>["one_time"]; total: number }) {
  const { t } = useLanguage();
  if (!lines.length) return null;
  return (
    <table className={`mb-5 w-full text-left text-[9.5pt] ${lines.length > 8 ? "" : "break-inside-avoid"}`}>
      <caption className="mb-1 text-left text-[11pt] font-bold">{title}</caption>
      <thead><tr className="border-b border-forge-text/40 text-forge-text-secondary"><th scope="col" className="py-1 font-medium">{t("Item")}</th><th scope="col" className="py-1 font-medium">{t("Where the price comes from")}</th><th scope="col" className="py-1 text-right font-medium">{t("Amount")}</th></tr></thead>
      <tbody>
        {[...lines].sort((a, b) => b.amount - a.amount).map((l, i) => (
          <tr key={i} className="break-inside-avoid border-b border-forge-text/10"><td className="py-1">{l.name}</td><td className="py-1 text-forge-text-secondary">{t(SOURCE[l.source])}</td><td className="py-1 text-right tabular-nums">{inr(l.amount)}</td></tr>
        ))}
        <tr className="font-bold"><td className="py-1.5" colSpan={2}>{t("Total")}</td><td className="py-1.5 text-right tabular-nums">{inr(total)}</td></tr>
      </tbody>
    </table>
  );
}

/** One block alone may run on into the second column. */
function Prose({ block, alone }: { block: BlueprintBlock; alone: boolean }) {
  const { t } = useLanguage();
  const same = block.statements.every((s) => s.basis === block.statements[0].basis);
  return (
    <div className={`mb-4 ${alone || block.statements.length > 5 ? "" : "break-inside-avoid"}`}>
      <Head>{t(block.title)} {same && <span className="ml-1 font-normal"><BasisTag basis={block.statements[0].basis} /></span>}</Head>
      <ul className="space-y-1.5 text-[10pt] leading-snug">
        {block.statements.map((s, i) => (
          <li key={i} className="break-inside-avoid">
            <span>{t(s.text)}</span>{!same && <span className="ml-2"><BasisTag basis={s.basis} /></span>}
            {s.detail && s.detail !== block.statements[i + 1]?.detail && <span className="block text-[9pt] text-forge-text-secondary">{t(s.detail)}</span>}
            {/^https?:/.test(s.link) && <span className="block break-all text-[8pt] text-forge-text-secondary">{s.link}</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Needs({ title, needs }: { title: string; needs?: DesignNeed[] }) {
  const { t } = useLanguage();
  if (!needs?.length) return null;
  return (
    <div className="mt-4 break-inside-avoid">
      <Head>{title}</Head>
      <ul className="grid grid-cols-2 gap-x-8 text-[9.5pt] leading-snug">
        {needs.map((n) => <li key={n.name} className="flex justify-between gap-3 border-b border-forge-text/10 py-1"><span>{t(n.name)}</span><span className="shrink-0 text-forge-text-secondary">{t(NEED_STATE[n.state])}</span></li>)}
      </ul>
    </div>
  );
}

/** What the app keeps and the parts it is made of, so the plan can be discussed with a developer. */
function Built({ app }: { app: SoftwareDoc }) {
  const { t } = useLanguage();
  if (!app.entities.length) return null;
  const name = (id: string) => app.entities.find((e) => e.id === id)?.name;
  return (
    <div className="mt-4 grid grid-cols-2 gap-8 break-inside-avoid text-[9.5pt] leading-snug">
      <div><Head>{t("What it keeps")}</Head><ul className="space-y-1">{app.entities.map((e) => <li key={e.id}><strong className="font-semibold">{e.name}</strong>: {e.fields.map((f) => f.split(":")[0]).join(", ")}{e.links.length > 0 && <span className="text-forge-text-secondary"> → {e.links.map((l) => name(l.to)).filter(Boolean).join(", ")}</span>}</li>)}</ul></div>
      <div><Head>{t("What people can do")}</Head><ul className="space-y-1">{app.requirements.map((r) => <li key={r.id}>{r.title} <span className="text-forge-text-secondary">({t(r.priority)})</span></li>)}</ul></div>
    </div>
  );
}

/** The Blueprint as a document on paper: a one-page summary, then the idea and its customers, the
 * evidence, designs, money, risks and the plan. Only print shows it, always in light colours. A
 * version saved earlier prints what it held: it is given no `records`, which are today's. */
export function BlueprintPaper({ doc, introduction, records, still, on }: { doc: BlueprintDocument; introduction: string; records: DeckRecords; still: string; on: string | null }) {
  const { t } = useLanguage();
  const { finance } = records;
  const p = doc.position;
  const drawings = designsOf(records);
  const customers = customersOf(doc);
  const risks = p ? risksOf(p) : [];
  const flow = finance?.cash_flow;
  const status: Record<string, string> = { todo: "To do", doing: "Doing", blocked: "Blocked", done: "Done" };
  const designs = doc.sections.flatMap((s) => s.blocks).find((b) => b.title === "Designs")?.statements ?? [];
  const written = (id: string, fresh = false) => {
    const section = doc.sections.find((s) => s.id === id);
    const blocks = section?.blocks.filter((b) => b.statements.length && !(p && ELSEWHERE.includes(b.title))) ?? [];
    const said = blocks.reduce((n, b) => n + b.statements.length, 0);
    return blocks.length > 0 && <Part title={t(section!.title)} fresh={fresh} whole={said < 10}><div className={said > 2 ? "columns-2 gap-8" : ""}>{blocks.map((b) => <Prose key={b.title} block={b} alone={blocks.length === 1} />)}</div></Part>;
  };
  return (
    <div data-theme="light" className="hidden bg-white text-[10pt] text-forge-text print:block">
      <style>{`@media print { @page { size: A4 portrait; margin: 16mm 15mm 18mm; @bottom-left { content: ${JSON.stringify(doc.name)}; font: 8pt sans-serif; color: #666; } @bottom-right { content: counter(page) " / " counter(pages); font: 8pt sans-serif; color: #666; } } html, body { background: #fff !important; } }`}</style>
      <header className="border-b-4 border-forge-accent pb-3">
        <p className="flex justify-between text-[9pt] text-forge-text-secondary"><span className="font-semibold text-forge-accent">{t("Venture Blueprint")}</span><span>{shortDate((on ?? new Date().toISOString()).slice(0, 10))}</span></p>
        {on && <p className="mt-1 text-[9pt] font-semibold">{t("An earlier version. Its figures, warnings and advice are from that day, not today.")}</p>}
        <h1 className="mt-1 text-[25pt] font-bold leading-tight tracking-tight">{doc.name}</h1>
        <p className="mt-1 text-[11pt] leading-snug">{introduction || doc.description}</p>
      </header>
      {p && (
        <>
          <section className="mt-4 rounded-[6px] bg-forge-accent/[.1] px-4 py-3">
            <h2 className="text-[9pt] font-semibold text-forge-accent">{t("Executive summary")}</h2>
            {customers.length > 0 && <p className="mb-1.5 text-[9.5pt]"><strong>{t("Who it is for")}:</strong> {customers.map((c) => <span key={c.text} className="mr-2">{t(c.text)} <BasisTag basis={c.basis} /></span>)}</p>}
            <p className="text-[15pt] font-bold leading-snug">{t(p.direction.title)}</p>
            <ul className="mt-2 list-disc space-y-0.5 pl-4 leading-snug">{p.direction.reasons.map((r) => <li key={r.text}>{t(r.text)}</li>)}</ul>
            <p className="mt-2 text-[9pt]"><strong>{t("What would change this")}:</strong> {t(p.direction.changes_if)}</p>
          </section>
          <div className="mt-4 grid grid-cols-2 gap-6">
            <section><Head>{t("Do people want it?")}</Head><DemandLadder demand={p.demand} /><p className="mt-2 text-[9pt]">{t(p.demand.title)}. {t(p.demand.does_not_show)}</p></section>
            <section><Head>{t("Is there enough money?")}</Head>{doc.figures ? <MoneyBars capital={doc.figures} /> : <p>{t(p.money.text)}</p>}
              {doc.figures?.break_even_units && <p className="mt-2 text-[9pt]">{t("Break-even")}: {doc.figures.break_even_units.toLocaleString("en-IN")} {t(doc.figures.volume ?? "sales a month")}</p>}
            </section>
          </div>
          {drawings.length > 0 && <div className="mt-4 grid h-[50mm] grid-flow-col gap-6 break-inside-avoid [grid-auto-columns:minmax(0,1fr)]">{drawings.slice(0, 2).map((one, i) => <DesignPicture key={i} records={one} still={still} small />)}</div>}
          <div className="mt-4 grid grid-cols-2 gap-6">
            {risks.length > 0 && <section><Head>{t("Risks and open questions")}</Head><ul className="list-disc space-y-1 pl-4 text-[9.5pt] leading-snug">{risks.slice(0, drawings.length ? 3 : 5).map((x) => <li key={x.text}>{t(x.text)}</li>)}</ul></section>}
            <section><Head>{t("Do this now")}</Head><p className="font-semibold">{t(p.next.title)}</p><p className="text-[9pt]">{t("Done when")}: {t(p.next.done_when)}</p>
              {p.then.length > 0 && <p className="mt-2 text-[9pt]"><strong>{t("Then")}:</strong> {p.then.map((x) => t(x.title)).join("; ")}</p>}
            </section>
          </div>
        </>
      )}
      <footer className="mt-5 break-inside-avoid border-t border-forge-text/30 pt-2 text-[8.5pt] text-forge-text-secondary">
        <p>{t("Every line says where it comes from")}: {BASES.map((b) => <span key={b} className="mr-3 inline-block"><BasisTag basis={b} /></span>)}</p>
        <p>{t("Planning figures from the founder's own records. Not a forecast, a valuation or professional advice.")}</p>
      </footer>
      {written("building", drawings.length > 0)}
      {p && p.alternatives.length > 0 && <section className="mt-4 break-inside-avoid"><Head>{t("Other ways to go about it")}</Head><ul className="list-disc space-y-1 pl-4 text-[9.5pt] leading-snug">{p.alternatives.map((a) => <li key={a.text}>{t(a.text)} <span className="text-forge-text-secondary">{t(a.detail)}</span></li>)}</ul></section>}
      {written("worth")}
      {written("support")}
      {(drawings.length > 0 || designs.length > 0) && (
        <Part title={t("The design")}>
          {designs.map((d) => <p key={d.text} className="mb-1">{t(d.text)} <span className="text-forge-text-secondary">{t(d.detail)}</span></p>)}
          {drawings.length > 0 && <p className="text-[9pt] text-forge-text-secondary">{t("A concept drawing. It has not been checked by an engineer, architect or safety officer.")}</p>}
          {drawings.map((one, i) => (
            // Screens keep their own height, so none is cut off at its menu.
            <div key={i} className={`${one.software ? "" : drawings.length > 1 ? "h-[150mm]" : "h-[84mm]"} mt-3 break-inside-avoid [&>figure]:h-full`}><DesignPicture records={one} still={still} whole /></div>
          ))}
          {records.software && <Built app={records.software} />}
          <Needs title={t("What it needs besides screens")} needs={records.softwareNeeds} />
          <Needs title={t("What it needs to work")} needs={records.productNeeds} />
        </Part>
      )}
      {finance && (
        <Part title={t("The money")}>
          <div className="mb-5 grid grid-cols-2 gap-8">
            <div className="break-inside-avoid"><Head>{t("What the capital is for")}</Head><Workings result={finance} /></div>
            <div>
              {finance.unit_economics && <div className="break-inside-avoid"><Head>{t(finance.words?.model === "subscription" ? "What one customer pays for, each month" : "What one sale is made of")}</Head><UnitBreakdown result={finance} /></div>}
              {flow && <div className="mt-5 break-inside-avoid"><Head>{t("Cash at the end of each month")}</Head><CashChart large series={Object.fromEntries(Object.entries(flow).map(([k, v]) => [k, v.months.map((m) => m.cash_at_end)]))} /></div>}
            </div>
          </div>
          {finance.cost_lines && <><Costs title={t("Set-up costs")} lines={finance.cost_lines.one_time} total={finance.capital.one_time_costs} /><Costs title={t("Costs every month")} lines={finance.cost_lines.monthly} total={finance.capital.monthly_fixed_costs ?? 0} /></>}
        </Part>
      )}
      {written("takes")}
      {written("uncertain")}
      {Boolean(doc.roadmap?.length) && (
        <Part title={t("The plan")}>
          <table className="w-full text-left text-[9.5pt]">
            <thead><tr className="border-b border-forge-text/40 text-forge-text-secondary">{["Task", "Due", "Status", "After"].map((h) => <th key={h} scope="col" className="py-1 pr-3 font-medium">{t(h)}</th>)}</tr></thead>
            {doc.roadmap!.map((m, i) => (
              <tbody key={i} className="break-inside-avoid">
                <tr><th scope="rowgroup" colSpan={4} className="pb-1 pt-3 text-[10.5pt] font-bold">{m.title || t("Not in a milestone")}{m.due && <span className="font-normal text-forge-text-secondary"> · {shortDate(m.due)}</span>}</th></tr>
                {m.tasks.map((x, j) => <tr key={j} className="border-b border-forge-text/10 align-top"><td className="py-1 pr-3">{x.title}</td><td className="whitespace-nowrap py-1 pr-3">{x.due ? shortDate(x.due) : "—"}</td><td className="whitespace-nowrap py-1 pr-3">{t(status[x.status] ?? x.status)}</td><td className="py-1 text-forge-text-secondary">{x.after.join(", ")}</td></tr>)}
              </tbody>
            ))}
          </table>
        </Part>
      )}
      {written("next")}
    </div>
  );
}
