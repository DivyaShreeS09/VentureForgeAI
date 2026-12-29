import { Meter, Panel, Pill } from "../../primitives/Workspace";
import { useState } from "react";
import * as api from "../../services/api";
import { ApiError } from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import { Button } from "../../primitives/Button";
import type { PatentSearch as Result, SearchPage } from "../../types/workspace";
import { KeepButton, KeptSources, Mentions, SetAsideList, useSources } from "./Sources";
import { Field, Notice, describeError, inputClass } from "./ui";

const years = (docs: { year?: number | string | null }[]) => {
  const ys = docs.map((d) => Number(d.year)).filter(Boolean);
  return ys.length ? `${Math.min(...ys)}–${Math.max(...ys)}` : "";
};

/** Real patent documents from a free source, each with its stage in plain words. */
export function PatentSearch({ startupId, canWrite }: { startupId: string; canWrite: boolean }) {
  const { t } = useLanguage();
  const [query, setQuery] = useState("");
  const kept = useSources(startupId);
  const [found, setFound] = useState<Result | null>(null);
  const [pages, setPages] = useState<SearchPage[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function search(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setFound(null);
    try {
      const result = await api.searchPatents(startupId, query);
      setFound(result);
      setPages(result.search_elsewhere);
    } catch (err) {
      setError(describeError(err));
      const detail = err instanceof ApiError ? (err.detail as { search_elsewhere?: SearchPage[] } | null) : null;
      setPages(detail?.search_elsewhere ?? []);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="patents-heading" className="space-y-4">
      <h2 id="patents-heading" className="font-semibold tracking-tight text-forge-4 text-forge-text">{t("Patent documents")}</h2>
      <p className="text-forge-1 text-forge-text-tertiary">
        {t("Searches patent abstracts republished by Europe PMC, mainly life sciences, health, food and chemistry. Only your search words are sent, so leave out anything you have not made public. A search can take up to a minute.")}
      </p>
      <form onSubmit={search} className="flex flex-wrap items-end gap-3 rounded-forge-lg metal-panel p-5">
        <Field label={t("What the invention is about")} className="min-w-[16rem] flex-1">
          <input className={inputClass} value={query} onChange={(e) => setQuery(e.target.value)} minLength={3} maxLength={200} disabled={!canWrite} />
        </Field>
        <Button type="submit" disabled={busy || query.trim().length < 3 || !canWrite}>{busy ? t("Searching…") : t("Search patents")}</Button>
      </form>
      <KeptSources kept={kept} canWrite={canWrite} />
      {!canWrite && <Notice>{t("Viewers cannot run searches.")}</Notice>}
      {error && <Notice tone="error">{error}</Notice>}
      {found && (
        <div aria-live="polite" className="space-y-3">
          <p className="text-forge-2 text-forge-text-secondary">
            {found.total_matches.toLocaleString("en-IN")} {t("records match; showing")} {found.documents.length}.
            {found.stale ? ` ${t("This is a saved copy; the service could not be reached.")}` : ""}
          </p>
          {found.documents.length > 0 && (
            <Panel title={t("What came back")} aside={<span className="text-forge-1 text-forge-text-tertiary">{years(found.documents)}</span>}>
              <Meter
                label={t("What came back")}
                parts={Object.entries(found.documents.reduce<Record<string, number>>((n, d) => ({ ...n, [d.stage_note]: (n[d.stage_note] ?? 0) + 1 }), {})).map(([label, value]) => ({ label: t(label), value, display: String(value) }))}
              />
            </Panel>
          )}
          <ul className="space-y-2">
            {found.documents.map((d) => (
              <li key={d.number} className="flex flex-wrap items-start justify-between gap-3 rounded-forge-lg metal-panel p-4 text-forge-1 text-forge-text-secondary">
                <div className="min-w-0 flex-1 basis-80">
                <p className="text-forge-2 text-forge-text">
                  <a className="underline underline-offset-4" href={d.url} target="_blank" rel="noreferrer">{d.number}{d.kind_code && !d.number.endsWith(d.kind_code) ? ` ${d.kind_code}` : ""}</a> · {d.title}
                </p>
                <p><Pill>{t(d.stage_note)}</Pill></p>
                <p>{[d.country, d.year, d.applicant, d.application_date && `${t("filed")} ${d.application_date}`].filter(Boolean).join(" · ")}</p>
                <Mentions words={d.mentions} />
                {d.abstract && <details><summary className="min-h-[44px] cursor-pointer py-2">{t("Abstract")}</summary><p>{d.abstract}</p></details>}
                </div>
                {canWrite && <KeepButton kept={kept} source={{ title: `${d.number} ${d.title}`.slice(0, 500), url: d.url, origin: `Patent: ${d.stage_note}`.slice(0, 200), year: Number(d.year) || null }} />}
              </li>
            ))}
          </ul>
          <SetAsideList items={found.set_aside} />
          <p className="text-forge-1 text-forge-text-tertiary">{found.source}. {found.limitations}</p>
        </div>
      )}
      {pages.length > 0 && (
        <p className="text-forge-1 text-forge-text-secondary">
          {t("Search the official pages yourself")}:{" "}
          {pages.map((p, i) => <span key={p.url}>{i > 0 && " · "}<a className="underline underline-offset-4 text-forge-text" href={p.url} target="_blank" rel="noreferrer">{p.name}</a></span>)}
        </p>
      )}
    </section>
  );
}
