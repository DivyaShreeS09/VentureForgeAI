import { AnimatePresence } from "framer-motion";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "../primitives/Button";
import { Chip } from "../primitives/Chip";
import { TextField } from "../primitives/TextField";
import { EmptyState, PageHeader } from "../primitives/Workspace";
import { useLanguage } from "../context/LanguageContext";
import { GlassCard } from "../primitives/GlassCard";
import type { ForgeSemanticState } from "../tokens/forge";
import { clearHistory, deleteHistoryEntry, exportHistoryAsJson, listHistory, type HistoryEntry } from "../services/localHistory";

// The stage the founder declared, not a readiness rubric.
const STAGE_STATE: Record<string, ForgeSemanticState> = {
  Idea: "notSureYet",
  Validating: "notSureYet",
  Building: "notSureYet",
  "Early Customers": "confirmed",
  Growing: "confirmed",
};

type SortKey = "newest" | "oldest" | "score";

const selectClasses =
  "rounded-forge-md border border-forge-text/[.12] bg-forge-surface-1 px-3 py-2 text-forge-2 " +
  "text-forge-text-secondary focus:border-forge-accent focus:outline-none transition-colors";

/** This browser's saved analyses for the signed-in account (services/localHistory.ts). */
export function HistoryPage() {
  const { t } = useLanguage();
  const [entries, setEntries] = useState<HistoryEntry[]>(() => listHistory());
  const [query, setQuery] = useState("");
  const [industryFilter, setIndustryFilter] = useState("all");
  const [sort, setSort] = useState<SortKey>("newest");

  const industries = useMemo(
    () => Array.from(new Set(entries.map((e) => e.industry).filter((v): v is string => !!v))),
    [entries],
  );

  const filtered = useMemo(() => {
    let list = entries.filter((e) => e.name.toLowerCase().includes(query.trim().toLowerCase()));
    if (industryFilter !== "all") list = list.filter((e) => e.industry === industryFilter);
    if (sort === "oldest") list = [...list].sort((a, b) => new Date(a.createdAt).getTime() - new Date(b.createdAt).getTime());
    if (sort === "score") list = [...list].sort((a, b) => (b.score ?? 0) - (a.score ?? 0));
    return list;
  }, [entries, query, industryFilter, sort]);

  function handleDelete(id: string) {
    deleteHistoryEntry(id);
    setEntries(listHistory());
  }

  function handleClearAll() {
    clearHistory();
    setEntries([]);
  }

  function handleExport() {
    const blob = new Blob([exportHistoryAsJson()], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "ventureforge-history.json";
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <main className="min-h-[100dvh] w-full px-4 pb-24 pt-20 font-forge-sans sm:px-6 md:pt-8">
      <div className="mx-auto max-w-[110rem]">
        <PageHeader
          eyebrow={t("Analysis History")}
          title={t("Track your progress")}
          actions={
            <>
            <Button variant="secondary" onClick={handleExport} disabled={entries.length === 0}>
              {t("Export report")}
            </Button>
            <Button
              variant="ghost"
              onClick={handleClearAll}
              disabled={entries.length === 0}
              className="text-forge-risk hover:text-forge-risk"
            >
              {t("Clear all history")}
            </Button>
            </>
          }
        >
          <p className="mt-1 text-forge-2 text-forge-text-secondary">{t("Analyses are listed from this browser for your account. The full record stays in your account.")}</p>
        </PageHeader>

        <div className="flex flex-wrap items-center gap-3">
          <div className="min-w-[220px] max-w-xs rounded-forge-md border border-forge-text/[.12] bg-forge-surface-1 px-4">
            <TextField value={query} onChange={setQuery} placeholder={t("Search analyses…")} aria-label={t("Search analyses")} />
          </div>
          <select
            value={industryFilter}
            onChange={(e) => setIndustryFilter(e.target.value)}
            aria-label={t("Filter by industry")}
            className={selectClasses}
          >
            <option value="all">{t("All Industries")}</option>
            {industries.map((i) => (
              <option key={i} value={i}>
                {i}
              </option>
            ))}
          </select>
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value as SortKey)}
            aria-label={t("Sort order")}
            className={selectClasses}
          >
            <option value="newest">{t("Newest First")}</option>
            <option value="oldest">{t("Oldest First")}</option>
            <option value="score">{t("Highest Score")}</option>
          </select>
        </div>

        <div className="mt-6 space-y-3">
          {filtered.length === 0 && (
            <EmptyState icon="history" action={entries.length === 0 && <Link to="/new/idea" className="metal-gold inline-flex min-h-[44px] items-center rounded-forge-md px-5 font-semibold">{t("Create your venture")}</Link>}>
              {t(entries.length === 0 ? "No analyses yet — start a new venture analysis to see it here." : "No analyses match your search or filters.")}
            </EmptyState>
          )}
          <AnimatePresence initial={false}>
            {filtered.map((e, i) => (
              <GlassCard
                key={e.analysisId}
                interactive
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, x: -12 }}
                transition={{ duration: 0.25, delay: Math.min(i * 0.03, 0.3) }}
                className="flex flex-wrap items-center justify-between gap-4 p-4"
              >
                <div className="min-w-0">
                  <p className="text-forge-2 font-medium text-forge-text">{e.name}</p>
                  <p className="mt-0.5 text-forge-1 text-forge-text-tertiary">
                    {e.industry ?? t("Unclassified")} · {new Date(e.createdAt).toLocaleString()}
                  </p>
                </div>
                <div className="flex items-center gap-4">
                  <Chip state={(e.stageLabel ? STAGE_STATE[e.stageLabel] : undefined) ?? "notSureYet"} label={e.stageLabel ?? t("Unclassified")} />
                  <span className="text-right" title={t("A pattern match with past startups, not a forecast of success")}>
                    <span className="font-semibold tracking-tight text-forge-4 text-forge-text">
                      {e.score ?? "—"}
                      <span className="text-forge-1 text-forge-text-tertiary">/100</span>
                    </span>
                    <span className="block text-forge-1 text-forge-text-tertiary">{t("Pattern signal")}</span>
                  </span>
                  <Link
                    to={`/analyses/${e.analysisId}`}
                    className="rounded-forge-md border border-forge-text/[.16] px-3 py-1.5 text-forge-1 font-medium text-forge-text-secondary transition-colors hover:border-forge-accent-2/50 hover:text-forge-text"
                  >
                    {t("View")}
                  </Link>
                  <button
                    onClick={() => handleDelete(e.analysisId)}
                    aria-label={`${t("Delete history entry for")} ${e.name}`}
                    className="rounded-forge-md border border-forge-text/[.12] px-2.5 py-1.5 text-forge-1 text-forge-text-tertiary transition-colors hover:border-forge-risk/40 hover:text-forge-risk"
                  >
                    ✕
                  </button>
                </div>
              </GlassCard>
            ))}
          </AnimatePresence>
        </div>
      </div>
    </main>
  );
}
