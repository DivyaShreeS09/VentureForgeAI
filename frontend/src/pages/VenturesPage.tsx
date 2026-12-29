import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { VentureCover } from "../components/brand/VentureCover";
import { inputClass } from "../components/planning/ui";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { Button } from "../primitives/Button";
import { Loading, EmptyState, PageHeader, Panel, Pill, Segmented } from "../primitives/Workspace";
import * as api from "../services/api";
import { ApiError } from "../services/api";
import type { VentureSummary } from "../types/assistant";

const ACCESS_LABEL = { owner: "Yours", editor: "Shared with you, can edit", viewer: "Shared with you, view only" } as const;
const quiet = "inline-flex min-h-[40px] items-center rounded-forge-md px-3 text-forge-1 text-forge-text-secondary hover:bg-forge-text/[.08] hover:text-forge-text";

/** Share of tasks done, read from the summary the founder home already counts. */
function taskShare(detail: string | undefined): number | null {
  const match = detail?.match(/(\d+) of (\d+) tasks done/);
  return match ? Number(match[1]) / Number(match[2]) : null;
}

/** Every venture the signed-in person can open. Each has its own memory and conversations. */
export function VenturesPage() {
  const { t } = useLanguage();
  const navigate = useNavigate();
  const isFounder = useAuth().user?.roles.includes("founder") ?? false;
  const [ventures, setVentures] = useState<VentureSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<Record<string, string>>({});
  const [query, setQuery] = useState("");
  const [show, setShow] = useState("all");

  const load = useCallback(async () => {
    try {
      setVentures(await api.listVentures());
    } catch {
      setError("Could not load your ventures. Check that the backend is running.");
      setVentures([]);
    }
  }, []);

  useEffect(() => {
    void load();
    if (!isFounder) return; // only founders have a page listing their progress
    api.getHome("founder").then(
      (home) => {
        const entries = home.sections.find((x) => x.title === "Your ventures")?.entries ?? [];
        setProgress(Object.fromEntries(entries.flatMap((e) => {
          const id = e.to.match(/ventures\/([^/]+)/)?.[1];
          return id ? [[id, e.detail]] : [];
        })));
      },
      () => undefined,
    );
  }, [load, isFounder]);

  async function create(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const venture = await api.createVenture(name.trim(), description.trim());
      navigate(`/ventures/${venture.id}/assistant`);
    } catch (err) {
      setError(err instanceof ApiError && typeof err.detail === "string" ? err.detail : "Could not create the venture.");
      setBusy(false);
    }
  }

  const shown = (ventures ?? []).filter(
    (v) => v.name.toLowerCase().includes(query.trim().toLowerCase()) && (show === "all" || (show === "mine") === (v.access === "owner")),
  );

  return (
    <main className="mx-auto min-h-[100dvh] max-w-[110rem] px-4 pb-24 pt-20 font-forge-sans sm:px-8 md:pt-8">
      <PageHeader
        title={t("My ventures")}
        actions={ventures && ventures.length > 0 && (
          <>
            <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} aria-label={t("Search ventures")} placeholder={t("Search ventures")} className={`${inputClass} !w-52`} />
            <Segmented label={t("Show")} value={show} onChange={setShow} options={[{ id: "all", label: t("All") }, { id: "mine", label: t("Yours") }, { id: "shared", label: t("Shared") }]} />
          </>
        )}
      >
        <p className="mt-1 text-forge-2 text-forge-text-secondary">{t("Pick up where you left off")}</p>
      </PageHeader>
      {error && <p role="alert" className="mb-4 text-forge-2 text-forge-risk">{t(error)}</p>}
      {ventures === null && <Loading />}
      {ventures?.length === 0 && !error && <EmptyState icon="ventures">{t("You have no ventures yet. Start one below.")}</EmptyState>}
      {ventures && ventures.length > 0 && shown.length === 0 && <EmptyState>{t("No venture matches your search.")}</EmptyState>}

      <section aria-label={t("Your ventures")} className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
        {shown.map((v) => {
          const share = taskShare(progress[v.id]);
          return (
            <article key={v.id} className="metal-panel hover-lift panel-in flex flex-col overflow-hidden rounded-forge-lg">
              <VentureCover id={v.id} name={v.name} className="h-24 w-full" />
              <div className="flex flex-1 flex-col p-5">
                <div className="flex items-start justify-between gap-3">
                  <h2 className="min-w-0 text-balance text-forge-4 font-semibold leading-snug tracking-tight">{v.name}</h2>
                  <Pill tone={v.access === "owner" ? "good" : "neutral"}>{t(ACCESS_LABEL[v.access])}</Pill>
                </div>
                {progress[v.id] && <p className="mt-2 text-forge-1 text-forge-text-secondary">{progress[v.id]}</p>}
                {share !== null && (
                  <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-forge-text/[.12]" aria-hidden="true">
                    <div className="h-full rounded-full" style={{ width: `${share * 100}%`, background: "var(--metal-gold)" }} />
                  </div>
                )}
                <div className="mt-auto flex flex-wrap items-center gap-1 pt-5">
                  <Link to={`/ventures/${v.id}/plan`} className="metal-gold inline-flex min-h-[40px] items-center rounded-forge-md px-4 text-forge-1 font-semibold">{t("Open venture")}</Link>
                  <Link to={`/ventures/${v.id}/assistant`} className={quiet}>{t("Assistant")}</Link>
                  <a href={api.ventureExportUrl(v.id)} download className={quiet} aria-label={`${t("Export")} ${v.name} (JSON)`}>{t("Export")}</a>
                </div>
              </div>
            </article>
          );
        })}
        <Link to="/new/idea" className="hover-lift flex min-h-[15rem] flex-col items-center justify-center gap-3 rounded-forge-lg border-2 border-dashed border-forge-accent/50 bg-forge-surface-1/50 p-6 text-center">
          <span aria-hidden="true" className="metal-gold flex h-14 w-14 items-center justify-center rounded-full text-forge-5">+</span>
          <span className="text-forge-3 font-semibold text-forge-text">{t("Create your venture")}</span>
          <span className="text-forge-1 text-forge-text-secondary">{t("Answer a few questions and get a business blueprint")}</span>
        </Link>
      </section>

      <Panel title={t("Quick start")} heading="h2" className="mt-8">
        <p className="-mt-2 text-forge-1 text-forge-text-secondary">{t("Skip the questions and talk to the assistant straight away.")}</p>
        <form onSubmit={create} className="mt-4 grid items-end gap-4 md:grid-cols-[14rem_minmax(0,1fr)_auto]">
          <label className="block text-forge-1 text-forge-text-secondary">
            {t("Name")}
            <input value={name} maxLength={120} required onChange={(e) => setName(e.target.value)} className={`${inputClass} mt-1`} />
          </label>
          <label className="block text-forge-1 text-forge-text-secondary">
            {t("In a sentence or two, what is it?")}
            <textarea value={description} rows={1} maxLength={2000} required minLength={10} onChange={(e) => setDescription(e.target.value)} className={`${inputClass} mt-1 block`} />
          </label>
          <Button type="submit" variant="secondary" disabled={busy || !name.trim() || description.trim().length < 10}>{t("Create and start talking")}</Button>
        </form>
      </Panel>
    </main>
  );
}
