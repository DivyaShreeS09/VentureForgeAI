import { useState, type ReactNode } from "react";
import { useLanguage } from "../../context/LanguageContext";
import type { BlueprintBlock, BlueprintDocument, FinanceResult } from "../../types/planning";
import { BASES, BasisTag } from "./BasisTag";
import { CashChart } from "./CashChart";
import { DesignPicture, Still, useDeckRecords } from "./DeckVisuals";
import { DemandLadder, MoneyBars } from "./Position";
import { UnitBreakdown, Workings } from "./Workings";
import { inr, shortDate } from "./ui";

const SOURCE = { quote: "Supplier quote", estimate: "Your estimate", user_entered: "Your figure" } as const;
/** Parts the first page, the money pages or the plan table already show in full. */
const ELSEWHERE = ["The idea", "Money", "What a sale leaves", "Things to buy or rent", "Needs attention", "Do next", "Held up", "Other ways to go about it", "Designs", "How it could start"];

function Part({ title, children, fresh }: { title: string; children: ReactNode; fresh?: boolean }) {
  return (
    <section className={`mt-7 ${fresh ? "break-before-page !mt-0" : ""}`}>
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
    <table className="mb-5 w-full break-inside-avoid text-left text-[9.5pt]">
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

function Prose({ block }: { block: BlueprintBlock }) {
  const { t } = useLanguage();
  const same = block.statements.every((s) => s.basis === block.statements[0].basis);
  return (
    <div className="mb-4 break-inside-avoid">
      <Head>{t(block.title)} {same && <span className="ml-1 font-normal"><BasisTag basis={block.statements[0].basis} /></span>}</Head>
      <ul className="space-y-1.5 text-[10pt] leading-snug">
        {block.statements.map((s, i) => (
          <li key={i}>
            <span>{t(s.text)}</span>{!same && <span className="ml-2"><BasisTag basis={s.basis} /></span>}
            {s.detail && s.detail !== block.statements[i + 1]?.detail && <span className="block text-[9pt] text-forge-text-secondary">{t(s.detail)}</span>}
            {/^https?:/.test(s.link) && <span className="block break-all text-[8pt] text-forge-text-secondary">{s.link}</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** The Blueprint as a document on paper: a one-page summary, then designs, money, evidence and
 * the plan. Only print shows it, always in light colours. A version saved earlier prints what it
 * held; today's designs and costs are left out of it. */
export function BlueprintPaper({ startupId, doc, introduction, current, on }: { startupId: string; doc: BlueprintDocument; introduction: string; current: boolean; on: string | null }) {
  const { t } = useLanguage();
  const live = useDeckRecords(startupId);
  const [still, setStill] = useState("");
  const records = current ? live : {};
  const { finance } = records;
  const p = doc.position;
  const pictured = Boolean(records.scene || records.software || records.product);
  const drawings = [records.scene, records.software, records.product].filter(Boolean).length;
  const flow = finance?.cash_flow;
  const status: Record<string, string> = { todo: "To do", doing: "Doing", blocked: "Blocked", done: "Done" };
  const designs = doc.sections.flatMap((s) => s.blocks).find((b) => b.title === "Designs")?.statements ?? [];
  return (
    <div data-theme="light" className="hidden bg-white text-[10pt] text-forge-text print:block">
      {current && live.product && <Still product={live.product} onImage={setStill} />}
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
            <p className="text-[9pt] font-semibold text-forge-accent">{t("Where the records point")}</p>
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
          <div className="mt-4 grid grid-cols-2 gap-6">
            <section><Head>{t("Still open")}</Head><ul className="list-disc space-y-1 pl-4 text-[9.5pt] leading-snug">{p.unresolved.slice(0, 5).map((x) => <li key={x.text}>{t(x.text)}</li>)}</ul></section>
            <section><Head>{t("Do this now")}</Head><p className="font-semibold">{t(p.next.title)}</p><p className="text-[9pt]">{t("Done when")}: {t(p.next.done_when)}</p>
              {p.then.length > 0 && <p className="mt-2 text-[9pt]"><strong>{t("Then")}:</strong> {p.then.map((x) => t(x.title)).join("; ")}</p>}
            </section>
          </div>
          {p.alternatives.length > 0 && <section className="mt-4 break-inside-avoid"><Head>{t("Other ways to go about it")}</Head><ul className="list-disc space-y-1 pl-4 text-[9.5pt] leading-snug">{p.alternatives.map((a) => <li key={a.text}>{t(a.text)} <span className="text-forge-text-secondary">{t(a.detail)}</span></li>)}</ul></section>}
        </>
      )}
      {(pictured || designs.length > 0) && (
        <Part title={t("The design")} fresh>
          {designs.map((d) => <p key={d.text} className="mb-1">{t(d.text)} <span className="text-forge-text-secondary">{t(d.detail)}</span></p>)}
          {[{ scene: records.scene }, { software: records.software }, { product: records.product }].map((one, i) => Object.values(one)[0] && (
            <div key={i} className={`${drawings > 1 ? "h-[150mm]" : "h-[92mm]"} mt-3 break-inside-avoid [&>figure]:h-full`}><DesignPicture records={one} still={still} /></div>
          ))}
          <p className="mt-2 text-[9pt] text-forge-text-secondary">{t("A concept drawing. It has not been checked by an engineer, architect or safety officer.")}</p>
        </Part>
      )}
      {finance && (
        <Part title={t("The money")} fresh={drawings !== 1}>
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
      {Boolean(doc.roadmap?.length) && (
        <Part title={t("The plan")} fresh={!finance}>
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
      {doc.sections.map((s) => {
        const blocks = s.blocks.filter((b) => b.statements.length && !(p && ELSEWHERE.includes(b.title)) );
        return blocks.length > 0 && <Part key={s.id} title={t(s.title)}><div className="columns-2 gap-8">{blocks.map((b) => <Prose key={b.title} block={b} />)}</div></Part>;
      })}
      <footer className="mt-6 break-inside-avoid border-t border-forge-text/30 pt-2 text-[8.5pt] text-forge-text-secondary">
        <p>{t("Every line says where it comes from")}: {BASES.map((b) => <span key={b} className="mr-3 inline-block"><BasisTag basis={b} /></span>)}</p>
        <p>{t("Planning figures from the founder's own records. Not a forecast, a valuation or professional advice.")}</p>
      </footer>
    </div>
  );
}
