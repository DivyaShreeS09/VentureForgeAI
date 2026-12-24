import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { setCurrentVenture } from "../app/currentVenture";
import { useLanguage } from "../context/LanguageContext";

import { Reveal } from "../components/reveal/Reveal";
import {
  ErrorBanner,
  LoadingBanner,
} from "../components/status/StatusBanner";
import { useAsync } from "../hooks/useAsync";
import {
  getAnalysis,
  getStartup,
} from "../services/api";
import {
  deleteHistoryEntry,
  recordAnalysis,
} from "../services/localHistory";

export function AnalysisResultPage() {
  const { analysisId } =
    useParams<{
      analysisId: string;
    }>();

  const navigate = useNavigate();
  const { t } = useLanguage();

  const {
    data,
    loading,
    error,
    errorStatus,
    run,
  } = useAsync(getAnalysis);

  const [
    reanalyzing,
    setReanalyzing,
  ] = useState(false);

  const [
    startupName,
    setStartupName,
  ] = useState<string | null>(
    null,
  );

  /*
   * Load the current analysis.
   */
  useEffect(() => {
    if (analysisId) {
      run(analysisId);
    }
  }, [analysisId, run]);

  /*
   * Remove a broken local-history
   * reference if the analysis
   * genuinely no longer exists.
   */
  useEffect(() => {
    if (
      analysisId &&
      errorStatus === 404
    ) {
      deleteHistoryEntry(
        analysisId,
      );
    }
  }, [
    analysisId,
    errorStatus,
  ]);

  /*
   * Load the startup name when the
   * analysis has completed.
   */
  useEffect(() => {
    if (
      !data ||
      data.status !== "COMPLETED"
    ) {
      return;
    }

    let cancelled = false;

    getStartup(data.startup_id)
      .then((startup) => {
        if (cancelled) {
          return;
        }

        recordAnalysis(
          startup.name,
          data,
        );

        setStartupName(startup.name);
        setCurrentVenture(startup);
      })
      .catch(() => {
        /** The name is supplementary: failing to load it must not block the report. */
      });

    return () => {
      cancelled = true;
    };
  }, [data]);

  /*
   * Start another analysis using
   * the existing status/polling flow.
   */
  function handleReanalyze() {
    if (!data) {
      return;
    }

    setReanalyzing(true);
    // The status page starts the analysis and waits for it. Opening the report straight away would
    // show an unfinished one.
    navigate(`/startups/${data.startup_id}/status`);
  }

  /*
   * Loading / error state.
   */
  if (
    loading ||
    error ||
    !data
  ) {
    return (
      <main className="min-h-[100dvh] font-forge-sans">
        <div className="mx-auto max-w-[860px] px-6 py-20 forge-sm:px-10">
          {loading && (
            <LoadingBanner message="Loading analysis..." />
          )}

          {error && (
            <ErrorBanner
              message={error}
            />
          )}
        </div>
      </main>
    );
  }

  /*
   * FINAL RESULT PAGE
   */
  return (
    <Reveal
      analysis={data}
      onReanalyze={
        handleReanalyze
      }
      reanalyzing={
        reanalyzing
      }
      startupName={
        startupName
      }
      actions={
        <>
          <Link to={`/ventures/${data.startup_id}/plan`} className="metal-gold flex min-h-[46px] items-center justify-center whitespace-nowrap rounded-forge-md px-4 text-forge-2 font-semibold">
            {t("Open your venture")}
          </Link>
          <button type="button" onClick={() => window.print()} className="metal-silver flex min-h-[46px] items-center justify-center whitespace-nowrap rounded-forge-md px-4 text-forge-2">
            {t("Print or save as PDF")}
          </button>
        </>
      }
    />
  );
}