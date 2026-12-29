import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import * as api from "../services/api";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { setCurrentVenture, useCurrentVenture } from "../app/currentVenture";
import { VentureDashboard } from "../components/home/VentureDashboard";
import { Orb } from "../components/brand/Orb";
import { describeError } from "../components/planning/ui";
import { useCommandCapsule } from "../primitives/CommandCapsule";
import { Icon } from "../primitives/Icon";
import { Loading, PageHeader, Panel, Pill, Segmented } from "../primitives/Workspace";
import type { HomeEntry, RoleHome } from "../types/workspace";

/** Each role's main destinations, most used first. */
const ACTIONS: Record<string, [string, string][]> = {
  founder: [["Create your venture", "/new/idea"], ["Find people and suppliers", "/network"]],
  collaborator: [["Find ventures to join", "/network?tab=discover&kind=collaboration"], ["Collaboration requests", "/network?tab=requests"], ["Offer your skills", "/network?tab=listings"], ["My profile", "/network?tab=profile"]],
  researcher: [["My research profile", "/network?tab=profile"], ["List research for use", "/network?tab=listings"], ["Find ventures that need research", "/network?tab=discover&kind=collaboration"], ["Shared ventures", "/ventures"]],
  mentor: [["Mentorship requests", "/network?tab=requests"], ["Find founders", "/network?tab=discover"], ["My expertise and availability", "/network?tab=profile"]],
  investor: [["Browse venture summaries", "/network?tab=discover&kind=venture_summary"], ["Interest you expressed", "/network?tab=requests"], ["My profile", "/network?tab=profile"]],
  supplier: [["Answer quotation requests", "/network?tab=requests"], ["My products and services", "/network?tab=listings"], ["My profile", "/network?tab=profile"]],
};

/** The id of the venture an entry opens, if it opens one. */
const ventureOf = (entry: HomeEntry) => entry.to.match(/^\/ventures\/([^/?]+)/)?.[1];

function greeting(): string {
  const hour = new Date().getHours();
  return hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
}

function Entry({ entry, large }: { entry: HomeEntry; large?: boolean }) {
  const { t } = useLanguage();
  const size = large ? "text-forge-4 font-semibold" : "text-forge-2 font-medium";
  const link = `${size}  text-forge-text decoration-forge-accent underline-offset-4 hover:underline`;
  return (
    <li className={`border-t border-forge-text/10 ${large ? "py-4" : "py-2"} first:border-t-0`}>
      <div className="flex items-baseline justify-between gap-3">
        {entry.to.startsWith("/") ? <Link className={link} to={entry.to}>{entry.title}</Link>
          : entry.to ? <a className={link} href={entry.to} target="_blank" rel="noreferrer">{entry.title}</a>
          : <span className="text-forge-2 text-forge-text">{entry.title}</span>}
        {entry.state && <Pill>{t(entry.state)}</Pill>}
      </div>
      {entry.detail && <p className={`${large ? "mt-1 text-forge-2" : "text-forge-1"} text-forge-text-secondary`}>{entry.detail}</p>}
    </li>
  );
}

/** The signed-in person's home for one of their roles. All six roles use this page; the server
 * decides what each contains, from saved records only. */
export function HomePage() {
  const { user } = useAuth();
  const { t } = useLanguage();
  const [params, setParams] = useSearchParams();
  const roles = user?.roles ?? [];
  const role = params.get("role") ?? user?.primary_role ?? "founder";
  const [home, setHome] = useState<RoleHome | null>(null);
  const [error, setError] = useState<string | null>(null);
  const known = Boolean(user);
  useEffect(() => {
    if (!known) return; // until the account loads, the role above is only a guess
    let current = true;
    setError(null);
    api.getHome(role).then((h) => current && setHome(h), (e) => current && setError(describeError(e)));
    return () => { current = false; };
  }, [role, known]);
  const filled = home?.role === role ? home.sections.filter((s) => s.entries.length) : [];
  const empty = home?.role === role ? home.sections.filter((s) => !s.entries.length) : [];
  // A founder's ventures are the dashboard itself; the other roles lead with their first list.
  const owned = role === "founder" ? (filled.find((s) => s.title === "Your ventures")?.entries ?? []) : [];
  const remembered = useCurrentVenture();
  const shown = owned.find((e) => ventureOf(e) === remembered?.id) ?? owned[0];
  const shownId = shown && ventureOf(shown);
  useEffect(() => {
    if (shown && shownId && shownId !== remembered?.id) setCurrentVenture({ id: shownId, name: shown.title });
  }, [shown, shownId, remembered?.id]);
  const palette = useCommandCapsule();
  const lists = shown ? filled.filter((s) => s.title !== "Your ventures" || owned.length > 1) : filled;
  const [main, ...others] = lists;
  return (
    <main className="mx-auto min-h-[100dvh] px-4 pb-16 pt-20 font-forge-sans sm:px-8 lg:pt-7">
      <PageHeader
        eyebrow={t(role)}
        title={`${t(greeting())}, ${user?.display_name ?? ""}`}
        actions={
          <>
            {roles.length > 1 && <Segmented label={t("Working as")} options={roles.map((r) => ({ id: r, label: t(r) }))} value={role} onChange={(r) => setParams({ role: r })} />}
            <button type="button" onClick={palette.open} className="metal-panel flex min-h-[48px] w-full items-center gap-3 rounded-full px-5 text-forge-2 text-forge-text-secondary hover:text-forge-text sm:w-[22rem]">
              <Icon name="search" className="h-5 w-5 text-forge-gold" />
              <span className="flex-1 truncate text-left">{t("Search ventures and pages")}</span>
              <kbd className="hidden rounded border border-forge-surface-border px-2 py-0.5 font-forge-sans text-[12px] sm:inline">Ctrl K</kbd>
            </button>
          </>
        }
      />
      {ACTIONS[role] && (
        <nav aria-label={t("Main tasks")} className="stagger mb-5 flex flex-wrap gap-3">
          {ACTIONS[role].map(([label, to], i) => (
            <Link key={label} to={to} className={`inline-flex min-h-[46px] items-center rounded-full px-6 text-forge-2 font-semibold ${i === 0 ? "metal-gold" : "metal-silver"}`}>{t(label)}</Link>
          ))}
        </nav>
      )}
      {error && <p role="alert" className="mt-6 text-forge-2 text-forge-risk">{error}</p>}
      {!home && !error && <Loading />}
      {home?.role === role && (
        <>
        {shown && shownId && <VentureDashboard venture={{ id: shownId, name: shown.title }} detail={shown.detail} />}
        <div className={`grid items-start gap-5 lg:grid-cols-[minmax(0,1.7fr)_minmax(20rem,1fr)] ${shown ? "mt-5" : ""}`}>
          {main ? (
            <section aria-label={t(main.title)} className="metal-panel panel-in rounded-forge-lg p-5 sm:p-7">
              <h2 className="mb-4 flex items-baseline gap-3 text-forge-5 font-semibold text-forge-text">
                {t(main.title)} <span className="text-forge-3 font-medium text-forge-accent">{main.entries.length}</span>
              </h2>
              <ul>{main.entries.map((e, i) => <Entry key={i} entry={e} large={!shown} />)}</ul>
            </section>
          ) : !shown && (
            <section aria-label={t(home.sections[0].title)} className="metal-panel lit-panel panel-in flex min-h-[26rem] flex-col justify-center rounded-forge-lg p-7 sm:p-12">
              <Orb className="absolute -right-6 top-1/2 hidden h-96 w-96 -translate-y-1/2 md:block" />
              <h2 className="relative max-w-lg text-forge-6 font-bold text-forge-text">{t(home.sections[0].title)}</h2>
              <p className="relative mt-2 max-w-md text-forge-3 text-forge-text-secondary">{t(home.sections[0].empty)}</p>
              {role === "founder" && <Link to="/new/idea" className="metal-gold relative mt-6 inline-flex min-h-[48px] items-center self-start rounded-full px-6 text-forge-3 font-semibold">{t("Describe your idea")}</Link>}
            </section>
          )}
          <div className="space-y-6">
            {others.map((s) => (
              <Panel key={s.title} title={`${t(s.title)} · ${s.entries.length}`}>
                <section aria-label={t(s.title)}><ul>{s.entries.map((e, i) => <Entry key={i} entry={e} />)}</ul></section>
              </Panel>
            ))}
            {empty.length > (main || shown ? 0 : 1) && (
              <Panel title={t("Nothing here yet")}>
                <dl className="divide-y divide-forge-text/10">
                  {empty.slice(main || shown ? 0 : 1).map((s) => (
                    <div key={s.title} className="py-3 first:pt-0 last:pb-0">
                      <dt className="text-forge-2 font-medium text-forge-text">{t(s.title)}</dt>
                      <dd className="text-forge-2 text-forge-text-tertiary">{t(s.empty)}</dd>
                    </div>
                  ))}
                </dl>
              </Panel>
            )}
          </div>
        </div>
        </>
      )}
    </main>
  );
}
