import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { setCurrentVenture } from "../app/currentVenture";
import { Assessment } from "../components/planning/Assessment";
import { Notice } from "../components/planning/ui";
import { useAsync } from "../hooks/useAsync";
import { Loading } from "../primitives/Workspace";
import { getAnalysis, getStartup } from "../services/api";

export function AnalysisResultPage() {
  const { analysisId } = useParams<{ analysisId: string }>();
  const navigate = useNavigate();
  const { data, loading, error, run } = useAsync(getAnalysis);
  const [name, setName] = useState<string | null>(null);

  useEffect(() => {
    if (analysisId) void run(analysisId);
  }, [analysisId, run]);

  useEffect(() => {
    if (data?.status !== "COMPLETED") return;
    let current = true;
    getStartup(data.startup_id).then(
      (startup) => {
        if (!current) return;
        setName(startup.name);
        setCurrentVenture(startup);
      },
      () => undefined, // the assessment is readable without the name
    );
    return () => { current = false; };
  }, [data]);

  if (loading || error || !data) {
    return (
      <main className="min-h-[100dvh] px-6 py-20 font-forge-sans">
        {error ? <Notice tone="error">{error}</Notice> : <Loading />}
      </main>
    );
  }
  // The status page starts the analysis and waits for it.
  return <Assessment key={data.id} analysis={data} name={name} onRunAgain={() => navigate(`/startups/${data.startup_id}/status`)} />;
}
