import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { PLACES, placeUrl } from "../../app/places";
import type { CurrentVenture } from "../../app/currentVenture";
import { useLanguage } from "../../context/LanguageContext";
import { Icon } from "../../primitives/Icon";
import { Pill } from "../../primitives/Workspace";
import * as api from "../../services/api";
import type { ExecutionView } from "../../types/execution";
import type { FinanceDocument, FinanceResult, PlanView } from "../../types/planning";
import { Orb } from "../brand/Orb";
import { VentureCover } from "../brand/VentureCover";
import { useGuide } from "../../hooks/useGuide";
import { NextSteps } from "../planning/NextSteps";
import { inr } from "../planning/ui";

const CARD = "metal-panel rounded-forge-lg p-5";
const MORE = "inline-flex min-h-[40px] items-center gap-2 text-forge-2 font-medium text-forge-gold hover:underline underline-offset-4";

/** Share of the venture's own tasks marked done. */
function Ring({ share, label }: { share: number; label: string }) {
  const round = 2 * Math.PI * 42;
  return (
    <div role="img" aria-label={label} className="relative h-32 w-32 shrink-0">
      <svg viewBox="0 0 100 100" className="h-full w-full -rotate-90">
        <defs>
          <linearGradient id="ring-metal" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#ffe7a6" />
            <stop offset="0.5" stopColor="#e5a937" />
            <stop offset="1" stopColor="#b8791d" />
          </linearGradient>
        </defs>
        <circle cx="50" cy="50" r="42" fill="none" strokeWidth="10" className="stroke-forge-text/10" />
        <circle cx="50" cy="50" r="42" fill="none" strokeWidth="10" stroke="url(#ring-metal)" strokeLinecap={share > 0 ? "round" : "butt"} strokeDasharray={`${share * round} ${round}`} className="transition-[stroke-dasharray] duration-700" />
      </svg>
      <span className="absolute inset-0 grid place-items-center text-forge-5 font-bold tabular-nums text-forge-text">{Math.round(share * 100)}%</span>
    </div>
  );
}

/** Expected monthly sales from the saved finance plan, at most eight bars. */
function SalesBars({ plan }: { plan: FinanceResult }) {
  const { t } = useLanguage();
  const [at, setAt] = useState<number | null>(null);
  const months = plan.cash_flow?.expected.months ?? [];
  const step = Math.max(1, Math.ceil(months.length / 8));
  const shown = months.filter((_, i) => i % step === 0);
  const top = Math.max(...shown.map((m) => m.revenue), 1);
  const read = shown[at ?? shown.length - 1];
  if (!shown.length) return null;
  return (
    <figure className="min-w-0 flex-1">
      <figcaption className="mb-3 text-forge-1 text-forge-text-secondary">
        {t("Expected sales")} · {t("month")} {read.month}: <span className="font-semibold text-forge-text">{inr(read.revenue)}</span>
      </figcaption>
      <div className="flex h-36 items-end gap-2 border-b border-forge-text/20" onMouseLeave={() => setAt(null)}>
        {shown.map((m, i) => (
          <button key={m.month} type="button" aria-label={`${t("month")} ${m.month}: ${inr(m.revenue)}`} onMouseEnter={() => setAt(i)} onFocus={() => setAt(i)} className="flex h-full flex-1 items-end">
            <span className="block w-full rounded-t-[4px] transition-[height] duration-500" style={{ height: `${Math.max((m.revenue / top) * 100, 1)}%`, background: "var(--bar)" }} />
          </button>
        ))}
      </div>
      <div aria-hidden="true" className="mt-1 flex gap-2 text-center text-[12px] text-forge-text-tertiary">{shown.map((m) => <span key={m.month} className="flex-1">{m.month}</span>)}</div>
    </figure>
  );
}

/** The current venture at a glance. Every figure is read from its saved plan and task list; where
 * nothing is saved yet the card says so and links to the place that fills it. */
export function VentureDashboard({ venture, detail }: { venture: CurrentVenture; detail?: string }) {
  const { t } = useLanguage();
  const guide = useGuide(venture.id);
  const [plan, setPlan] = useState<PlanView<FinanceDocument, FinanceResult> | null>(null);
  const [execution, setExecution] = useState<ExecutionView | null>(null);
  // The owner counts too; the server lists only those the owner added.
  const [people, setPeople] = useState<number | null>(null);
  useEffect(() => {
    let current = true;
    setPlan(null);
    setExecution(null);
    setPeople(null);
    api.getFinance(venture.id).then((x) => current && setPlan(x), () => undefined);
    api.getExecution(venture.id).then((x) => current && setExecution(x), () => undefined);
    api.listMembers(venture.id).then((x) => current && setPeople(x.length + 1), () => undefined);
    return () => { current = false; };
  }, [venture.id]);

  const tasks = execution?.document?.tasks ?? [];
  const open = tasks.filter((x) => x.status !== "done" && x.status !== "cancelled");
  const today = new Date().toISOString().slice(0, 10);
  const overdue = open.filter((x) => x.due && String(x.due) < today).length;
  const share = tasks.length ? tasks.filter((x) => x.status === "done").length / tasks.length : 0;
  const next = [...open].sort((a, b) => String(a.due ?? "9999").localeCompare(String(b.due ?? "9999"))).slice(0, 5);
  const saved = plan?.saved ? plan.result : null;
  // The workspaces this venture is likely to need come first; the rest stay one press away.
  const fits = (id: string) => !guide?.workspaces.length || guide.workspaces.includes(id);
  const places = [...PLACES].sort((a, b) => Number(fits(b.id)) - Number(fits(a.id)));
  const link = (tab: string) => `/ventures/${venture.id}/plan?tab=${tab}`;

  return (
    <div className="stagger space-y-5">
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
        <section aria-label={t("Continue your venture")} className={`${CARD} lit-panel flex flex-col gap-5 !p-4 sm:flex-row`}>
          <VentureCover id={venture.id} name={venture.name} className="h-44 w-full shrink-0 rounded-forge-md sm:w-64" />
          <div className="flex min-w-0 flex-1 flex-col py-1">
            <h2 className="text-forge-2 text-forge-text-secondary">{t("Continue your venture")}</h2>
            <p className="mt-1 line-clamp-2 text-forge-5 font-bold leading-tight tracking-tight text-forge-text first-letter:uppercase">{venture.name}</p>
            {detail && <p className="mt-2 line-clamp-2 text-forge-2 text-forge-text-secondary">{detail}</p>}
            <Link to={link("overview")} aria-label={`${t("Open venture")}: ${venture.name}`} className="metal-gold ml-auto mt-auto grid h-12 w-12 place-items-center rounded-full transition-transform hover:translate-x-1">
              <Icon name="arrow" />
            </Link>
          </div>
        </section>
        <section aria-label={t("Venture progress")} className={`${CARD} flex flex-wrap items-center gap-x-8 gap-y-4`}>
          <div className="flex items-center gap-5">
            <Ring share={share} label={`${Math.round(share * 100)}% ${t("of tasks done")}`} />
            <div>
              <h2 className="text-forge-3 font-semibold">{t("Venture progress")}</h2>
              <p className="mt-1 max-w-[12rem] text-forge-1 text-forge-text-secondary">{tasks.length ? t("of tasks done") : t("No tasks yet. Your launch plan will fill this in.")}</p>
            </div>
          </div>
          <dl className="flex flex-1 divide-x divide-forge-text/10 text-center">
            {([["Open tasks", execution ? open.length : "–"], ["Overdue", execution ? overdue : "–"], ["People", people ?? "–"]] as const).map(([label, value]) => (
              <div key={label} className="flex min-w-[5rem] flex-1 flex-col-reverse px-2">
                <dt className="text-forge-1 text-forge-text-secondary">{t(label)}</dt>
                <dd className="text-forge-6 font-bold tabular-nums text-forge-text">{value}</dd>
              </div>
            ))}
          </dl>
        </section>
      </div>

      <NextSteps startupId={venture.id} guide={guide} />

      <nav aria-label={t("Workspaces")} className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-5 2xl:grid-cols-10">
        {places.map((p) => (
          <Link key={p.id} to={placeUrl(venture.id, p)} className={`metal-panel hover-lift ${fits(p.id) ? "" : "opacity-60 hover:opacity-100"} flex min-h-[112px] flex-col items-center justify-center gap-3 rounded-forge-lg px-2 text-center text-forge-2 font-medium text-forge-text`}>
            <span className="icon-seat h-11 w-11"><Icon name={p.icon} className="h-6 w-6" /></span>
            {t(p.label)}
            {!fits(p.id) && <span className="-mt-2 text-forge-1 font-normal text-forge-text-secondary">{t("Optional")}</span>}
          </Link>
        ))}
      </nav>

      <div className="grid gap-5 lg:grid-cols-2 xl:grid-cols-[minmax(0,1.25fr)_minmax(0,1.15fr)_minmax(0,0.8fr)]">
        <section aria-label={t("Financial snapshot")} className={`${CARD} flex flex-col`}>
          <h2 className="mb-4 text-forge-3 font-semibold">{t("Financial snapshot")}</h2>
          {saved ? (
            <div className="flex flex-1 flex-wrap items-start gap-6">
              <SalesBars plan={saved} />
              <dl className="grid min-w-[9rem] grid-cols-2 gap-4 sm:grid-cols-1">
                <div><dd className="text-forge-4 font-bold tabular-nums text-forge-text">{inr(saved.capital.total)}</dd><dt className="text-forge-1 text-forge-text-secondary">{t("Capital needed")}</dt></div>
                {saved.break_even?.units_per_month !== undefined && <div><dd className="text-forge-4 font-bold tabular-nums text-forge-text">{Math.ceil(saved.break_even.units_per_month).toLocaleString("en-IN")}</dd><dt className="text-forge-1 text-forge-text-secondary">{t("sales a month to break even")}</dt></div>}
              </dl>
            </div>
          ) : (
            <p className="flex-1 text-forge-2 text-forge-text-secondary">{t(plan ? "No finance plan saved yet. Enter your costs and prices to see capital, break-even and monthly sales here." : "Loading…")}</p>
          )}
          <Link to={link("finance")} className={`${MORE} mt-3`}>{t("Open finance")} <Icon name="arrow" className="h-4 w-4" /></Link>
        </section>
        <section aria-label={t("Upcoming tasks")} className={`${CARD} flex flex-col`}>
          <h2 className="mb-3 text-forge-3 font-semibold">{t("Upcoming tasks")}</h2>
          {next.length ? (
            <ul className="flex-1 divide-y divide-forge-text/10">
              {next.map((x) => (
                <li key={String(x.id)} className="flex min-h-[48px] items-center gap-3 py-2 text-forge-2">
                  <span aria-hidden="true" className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: "var(--metal-gold)" }} />
                  <span className="min-w-0 flex-1 truncate text-forge-text">{String(x.title)}</span>
                  {Boolean(x.priority) && <Pill tone={x.priority === "high" ? "warn" : "neutral"}>{t(String(x.priority))}</Pill>}
                  <span className={`w-24 text-right text-forge-1 tabular-nums ${x.due && String(x.due) < today ? "font-semibold text-forge-risk" : "text-forge-text-secondary"}`}>{x.due ? new Date(String(x.due)).toLocaleDateString("en-IN", { day: "numeric", month: "short" }) : t("no date")}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="flex-1 text-forge-2 text-forge-text-secondary">{t(execution ? "Nothing is due. Tasks you add or approve appear here in date order." : "Loading…")}</p>
          )}
          <Link to={link("launch")} className={`${MORE} mt-3`}>{t("Open launch plan")} <Icon name="arrow" className="h-4 w-4" /></Link>
        </section>
        <section aria-label={t("Assistant")} className={`${CARD} flex flex-col items-center text-center lg:col-span-2 xl:col-span-1`}>
          <h2 className="self-start text-forge-3 font-semibold">{t("Assistant")}</h2>
          <Orb className="my-1 h-40 w-40" />
          <p className="max-w-xs text-forge-2 text-forge-text-secondary">{t("Ask, analyse, design or plan your next step.")}</p>
          <Link to={`/ventures/${venture.id}/assistant`} className="metal-gold mt-4 inline-flex min-h-[48px] w-full max-w-sm items-center justify-center gap-3 rounded-full px-6 text-forge-2 font-semibold">{t("Start a conversation")} <Icon name="arrow" className="h-4 w-4" /></Link>
        </section>
      </div>
    </div>
  );
}
