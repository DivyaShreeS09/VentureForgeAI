import { useEffect, useState } from "react";
import * as api from "../../services/api";
import { Button } from "../../primitives/Button";
import { useLanguage } from "../../context/LanguageContext";
import type { PublicationSearch } from "../../types/planning";
import { Field, Notice, describeError, inputClass } from "./ui";
import { PatentSearch } from "./PatentSearch";
import { ReadinessPanel } from "./ReadinessPanel";
import { KeepButton, KeptSources, Mentions, SetAsideList, useSources } from "./Sources";
import { useGuide } from "../../hooks/useGuide";

/** One research tool, chosen in the workspace's section row. */
export function ResearchPanel({ startupId, canWrite, isOwner = false, tool = "publications" }: { startupId: string; canWrite: boolean; isOwner?: boolean; tool?: "publications" | "patents" | "readiness" }) {
  if (tool === "patents") return <PatentSearch startupId={startupId} canWrite={canWrite} />;
  if (tool === "readiness") return <ReadinessPanel startupId={startupId} canWrite={canWrite} isOwner={isOwner} />;
  return <Publications startupId={startupId} canWrite={canWrite} />;
}

function Publications({ startupId, canWrite }: { startupId: string; canWrite: boolean }) {
  const { t } = useLanguage();
  const [query, setQuery] = useState("");
  const kept = useSources(startupId);
  // What the venture is makes a fair first topic; it is only searched when asked.
  const topic = useGuide(startupId)?.topic;
  useEffect(() => { if (topic) setQuery((q) => q || topic); }, [topic]);
  const [found, setFound] = useState<PublicationSearch | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function search(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setFound(await api.searchPublications(startupId, query));
    } catch (err) {
      setError(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="research-heading" className="space-y-4">
      <h2 id="research-heading" className="font-semibold tracking-tight text-forge-4 text-forge-text">{t("Research publications")}</h2>
      <p className="text-forge-1 text-forge-text-tertiary">
        {t("Finds published studies on a topic. Only your search words are sent. A study on a similar topic does not show that your own idea works: read it, then note what it tells you.")}
      </p>
      <form onSubmit={search} className="flex flex-wrap items-end gap-3 rounded-forge-lg metal-panel p-5">
        <Field label={t("Topic")} className="min-w-[16rem] flex-1">
          <input className={inputClass} value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t("For example: solar phone charging in public places")} minLength={3} maxLength={200} disabled={!canWrite} />
        </Field>
        <Button type="submit" disabled={busy || query.trim().length < 3 || !canWrite}>{busy ? t("Searching…") : t("Search publications")}</Button>
      </form>
      <KeptSources kept={kept} canWrite={canWrite} />
      {!canWrite && <Notice>{t("Viewers cannot run searches.")}</Notice>}
      {error && <Notice tone="error">{error}</Notice>}
      {found && (
        <div aria-live="polite" className="space-y-3">
          <p className="text-forge-2 text-forge-text-secondary">
            {found.total_matches.toLocaleString("en-IN")} {t("records match; showing")} {found.publications.length}.
            {found.stale ? ` ${t("This is a saved copy; the service could not be reached.")}` : ""}
          </p>
          <ul className="space-y-3">
            {found.publications.map((p) => (
              <li key={p.url} className="flex flex-wrap items-start justify-between gap-3 rounded-forge-lg metal-panel p-4 text-forge-1 text-forge-text-secondary">
                <div className="min-w-0 flex-1 basis-80">
                <p className="text-forge-2 text-forge-text">{p.title}</p>
                <p>{p.authors.slice(0, 3).join(", ")}{p.authors.length > 3 ? " et al." : ""} · {p.year ?? "n.d."} · {p.venue || t("venue not listed")}</p>
                <p><strong>{p.kind}</strong> — {p.peer_review_note}</p>
                <Mentions words={p.mentions} />
                <p>
                  {t("Cited")} {p.cited_by} {t("times")}
                  {p.doi && <> · <a className="underline underline-offset-4 text-forge-text" href={p.doi} target="_blank" rel="noreferrer">DOI</a></>}
                </p>
                </div>
                {canWrite && <KeepButton kept={kept} source={{ title: p.title, url: p.doi ?? p.url, origin: [p.kind, p.venue].filter(Boolean).join(", ").slice(0, 200), year: p.year }} />}
              </li>
            ))}
          </ul>
          <SetAsideList items={found.set_aside} />
          <p className="text-forge-1 text-forge-text-tertiary">{found.license_note} {found.limitations}</p>
        </div>
      )}
    </section>
  );
}
