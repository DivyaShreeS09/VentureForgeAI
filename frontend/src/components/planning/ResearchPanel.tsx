import { useState } from "react";
import * as api from "../../services/api";
import { Button } from "../../primitives/Button";
import { useLanguage } from "../../context/LanguageContext";
import type { PublicationSearch } from "../../types/planning";
import { Field, Notice, describeError, inputClass } from "./ui";
import { PatentSearch } from "./PatentSearch";
import { ReadinessPanel } from "./ReadinessPanel";

/** One research tool, chosen in the workspace's section row. */
export function ResearchPanel({ startupId, canWrite, isOwner = false, tool = "publications" }: { startupId: string; canWrite: boolean; isOwner?: boolean; tool?: "publications" | "patents" | "readiness" }) {
  if (tool === "patents") return <PatentSearch startupId={startupId} canWrite={canWrite} />;
  if (tool === "readiness") return <ReadinessPanel startupId={startupId} canWrite={canWrite} isOwner={isOwner} />;
  return <Publications startupId={startupId} canWrite={canWrite} />;
}

function Publications({ startupId, canWrite }: { startupId: string; canWrite: boolean }) {
  const { t } = useLanguage();
  const [query, setQuery] = useState("");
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
        {t("Searches OpenAlex, an open index of scholarly work, or Crossref if OpenAlex cannot answer. Only your search words are sent. Results are real records with their DOI; they are not a review of the evidence, and nothing here says an idea is patentable or safe to sell.")}
      </p>
      <form onSubmit={search} className="flex flex-wrap items-end gap-3 rounded-forge-lg metal-panel p-5">
        <Field label={t("Topic")} className="min-w-[16rem] flex-1">
          <input className={inputClass} value={query} onChange={(e) => setQuery(e.target.value)} minLength={3} maxLength={200} disabled={!canWrite} />
        </Field>
        <Button type="submit" disabled={busy || query.trim().length < 3 || !canWrite}>{busy ? t("Searching…") : t("Search publications")}</Button>
      </form>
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
              <li key={p.url} className="rounded-forge-lg metal-panel p-4 text-forge-1 text-forge-text-secondary">
                <p className="text-forge-2 text-forge-text">{p.title}</p>
                <p>{p.authors.slice(0, 3).join(", ")}{p.authors.length > 3 ? " et al." : ""} · {p.year ?? "n.d."} · {p.venue || t("venue not listed")}</p>
                <p><strong>{p.kind}</strong> — {p.peer_review_note}</p>
                <p>
                  {t("Cited")} {p.cited_by} {t("times")}
                  {p.doi && <> · <a className="underline underline-offset-4 text-forge-text" href={p.doi} target="_blank" rel="noreferrer">DOI</a></>}
                </p>
              </li>
            ))}
          </ul>
          <p className="text-forge-1 text-forge-text-tertiary">{found.license_note} {found.limitations}</p>
        </div>
      )}
    </section>
  );
}
