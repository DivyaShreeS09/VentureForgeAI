import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ForgeSequence } from "../components/forge/ForgeSequence";
import { useAnalysisProgress } from "../hooks/useAnalysisProgress";
import { useAsync } from "../hooks/useAsync";
import { Button } from "../primitives";
import { analyzeStartup } from "../services/api";
import { useLanguage } from "../context/LanguageContext";

/** Starts the analysis, shows its stages as the server reports them (SSE, or polling if that
 * fails), and opens the report as soon as the server says it is complete. */
export function AnalysisStatusPage() {
  const { t } = useLanguage();
  const { startupId } = useParams<{ startupId: string }>();
  const navigate = useNavigate();
  const { error: startError, run } = useAsync(analyzeStartup);
  const [analysisId, setAnalysisId] = useState<string | null>(null);
  const started = useRef(false);
  const navigated = useRef(false);
  // The router keeps this component mounted when only :startupId changes, so the refs are reset
  // here; otherwise a second analysis would never start.
  const trackedStartupId = useRef<string | undefined>(undefined);
  if (trackedStartupId.current !== startupId) {
    trackedStartupId.current = startupId;
    started.current = false;
    navigated.current = false;
  }

  useEffect(() => {
    if (!startupId || started.current) return;
    started.current = true;
    setAnalysisId(null);
    run(startupId).then((analysis) => {
      if (analysis) setAnalysisId(analysis.id);
    });
  }, [startupId, run]);

  const { analysis, pollError } = useAnalysisProgress(analysisId);

  useEffect(() => {
    if (analysis?.status === "COMPLETED" && !navigated.current) {
      navigated.current = true;
      navigate(`/analyses/${analysis.id}`, { replace: true });
    }
  }, [analysis, navigate]);

  function retry() {
    if (!startupId) return;
    started.current = true;
    navigated.current = false;
    setAnalysisId(null);
    run(startupId).then((res) => {
      if (res) setAnalysisId(res.id);
    });
  }

  const requestFailed = !!startError;
  const orchestratorFailed = analysis?.status === "FAILED";
  const stalled = !!pollError && !requestFailed && !orchestratorFailed;

  return (
    <main className="flex min-h-[100dvh] w-full flex-col items-center justify-center px-6 py-20 font-forge-sans forge-sm:px-10">
      <div className="mx-auto flex w-full max-w-3xl flex-col items-center text-center">
        <h1 className="font-semibold tracking-tight text-forge-6 leading-[1.15] text-forge-text forge-sm:text-forge-7">
          {t("Thinking through your venture")}
        </h1>
        <p className="mt-3 max-w-xl text-forge-3 text-forge-text-secondary">
          {t("Each stage lights up when its part of the analysis has finished.")}
        </p>

        <div className="mt-12 w-full">
          <ForgeSequence analysis={analysis} failed={requestFailed || stalled} />
        </div>

        {(requestFailed || orchestratorFailed || stalled) && (
          <div className="mt-10 flex flex-col items-center gap-4">
            <p role="alert" className="text-forge-2 text-forge-risk">
              {requestFailed
                ? startError
                : stalled
                  ? t("This is taking longer than it should. Your analysis may still be running — you can wait, or retry.")
                  : (analysis?.error_message ?? t("The analysis could not finish."))}
            </p>
            <Button variant="secondary" onClick={retry}>
              {t("Retry analysis")}
            </Button>
          </div>
        )}
      </div>
    </main>
  );
}
