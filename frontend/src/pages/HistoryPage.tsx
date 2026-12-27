import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Notice, describeError, inputClass } from "../components/planning/ui";
import { useLanguage } from "../context/LanguageContext";
import { Button } from "../primitives/Button";
import { EmptyState, Loading, PageHeader, Panel, Pill } from "../primitives/Workspace";
import * as api from "../services/api";
import type { HistoryRow } from "../types/workspace";

const day = (at: string) => new Date(at).toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" });

const FIRST_DAYS = 3;
const at = (when: string) => new Date(when).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" });

/** Repeated saves of one record on one day become one line, newest first. */
function grouped(rows: HistoryRow[]): HistoryRow[][] {
  const groups = new Map<string, HistoryRow[]>();
  for (const r of rows) {
    const key = `${r.startup_id}|${r.to}|${r.what}`;
    groups.set(key, [...(groups.get(key) ?? []), r]);
  }
  return [...groups.values()];
}

/** What was saved in every venture the person can open, by day. Nothing here is ever overwritten. */
export function HistoryPage() {
  const { t } = useLanguage();
  const [rows, setRows] = useState<HistoryRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [venture, setVenture] = useState("");
  const [limit, setLimit] = useState(FIRST_DAYS);
  useEffect(() => { api.getHistory().then(setRows, (e) => setError(describeError(e))); }, []);

  const ventures = useMemo(() => new Map(rows?.map((r) => [r.startup_id, r.venture])), [rows]);
  const wanted = query.trim().toLowerCase();
  const shown = (rows ?? []).filter((r) => (!venture || r.startup_id === venture) && `${r.venture} ${t(r.what)} ${r.detail}`.toLowerCase().includes(wanted));
  const days = [...new Set(shown.map((r) => day(r.at)))];

  return (
    <main className="mx-auto min-h-[100dvh] w-full max-w-[72rem] px-4 pb-24 pt-20 font-forge-sans sm:px-6 md:pt-8">
      <PageHeader
        title={t("History")}
        actions={Boolean(rows?.length) && (
          <>
            <input type="search" className={`${inputClass} !w-56`} value={query} onChange={(e) => setQuery(e.target.value)} aria-label={t("Search history")} placeholder={t("Search history")} />
            <select className={`${inputClass} !w-56`} value={venture} onChange={(e) => setVenture(e.target.value)} aria-label={t("Venture")}>
              <option value="">{t("All ventures")}</option>
              {[...ventures].map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select>
          </>
        )}
      >
        <p className="mt-1 text-forge-2 text-forge-text-secondary">{t("Everything saved in your ventures, newest first. Earlier versions are kept.")}</p>
      </PageHeader>
      {error && <Notice tone="error">{error}</Notice>}
      {!rows && !error && <Loading />}
      {rows && shown.length === 0 && (
        <EmptyState icon="history" action={rows.length === 0 && <Link to="/new/idea" className="metal-gold inline-flex min-h-[44px] items-center rounded-forge-md px-5 font-semibold">{t("Create your venture")}</Link>}>
          {t(rows.length === 0 ? "Nothing is saved yet. Plans, designs and searches you save appear here." : "Nothing matches your search.")}
        </EmptyState>
      )}
      <div className="space-y-5">
        {days.slice(0, limit).map((d) => (
          <Panel key={d} title={d} heading="h2">
            <ul className="divide-y divide-forge-text/10">
              {grouped(shown.filter((r) => day(r.at) === d)).map(([r, ...earlier]) => (
                <li key={`${r.to}${r.what}${r.at}`} className="grid items-baseline gap-x-5 gap-y-1 py-3 text-forge-2 sm:grid-cols-[4.5rem_minmax(0,15rem)_minmax(0,1fr)]">
                  <time dateTime={r.at} className="text-forge-1 tabular-nums text-forge-text-tertiary">{at(r.at)}</time>
                  <span>
                    <Link to={r.to} className="font-medium text-forge-text underline-offset-4 hover:underline">{t(r.what)}</Link>{" "}
                    {r.version !== null && <Pill>v{r.version}</Pill>}
                    <span className="block text-forge-1 text-forge-text-tertiary">{r.venture}</span>
                  </span>
                  <span className="text-forge-1 text-forge-text-secondary">
                    <span title={r.detail} className="line-clamp-1">{r.detail}</span>
                    {earlier.length > 0 && (
                      <details className="mt-1 text-forge-text-tertiary">
                        <summary className="cursor-pointer">{t("Earlier versions")} ({earlier.length})</summary>
                        <ul className="mt-1 space-y-1">
                          {earlier.map((e) => <li key={e.at}>{at(e.at)}{e.version !== null && ` · v${e.version}`} · {e.detail}</li>)}
                        </ul>
                      </details>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          </Panel>
        ))}
        {days.length > limit && <Button variant="secondary" type="button" onClick={() => setLimit(limit + 7)}>{t("Show older")}</Button>}
      </div>
    </main>
  );
}
