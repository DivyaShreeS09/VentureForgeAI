import { useEffect, useState } from "react";
import type { Analysis } from "../../types/api";
import { useLanguage } from "../../context/LanguageContext";
import { correctIndustry, getTaxonomy } from "../../services/api";
import { describeError, inputClass, quietButton } from "./ui";

const TAXONOMY_FETCH_FALLBACK_DOMAINS = ["Enterprise AI", "General Consumer App"];

function useTaxonomy() {
  const [domains, setDomains] = useState<string[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    getTaxonomy()
      .then((res) => {
        if (cancelled) return;
        setDomains(res.domains.map((d) => d.id));
      })
      .catch((err) => {
        if (cancelled) return;
        setError(describeError(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return { domains, loading, error };
}

/** Lets a founder correct `venture_positioning.primary_domain` from the controlled taxonomy. */
export function PositioningCorrection({
  analysisId,
  currentPrimaryDomain,
  onCorrected,
}: {
  analysisId: string;
  currentPrimaryDomain: string;
  onCorrected: (updated: Analysis) => void;
}) {
  const { t } = useLanguage();
  const [selected, setSelected] = useState(currentPrimaryDomain);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { domains, loading: taxonomyLoading, error: taxonomyError } = useTaxonomy();

  async function handleSubmit() {
    if (selected === currentPrimaryDomain) return;
    setSubmitting(true);
    setError(null);
    try {
      const updated = await correctIndustry(analysisId, { primary_domain: selected });
      onCorrected(updated);
    } catch (err) {
      setError(describeError(err));
    } finally {
      setSubmitting(false);
    }
  }

  if (taxonomyLoading) return <p className="text-forge-1 text-forge-text-secondary">{t("Loading…")}</p>;

  const known = domains ?? TAXONOMY_FETCH_FALLBACK_DOMAINS;
  // Without this the list would show its first industry as if it were the current reading.
  const domainOptions = known.includes(currentPrimaryDomain) ? known : [currentPrimaryDomain, ...known];

  return (
    <div className="flex flex-wrap items-end gap-2 pb-2">
      <label className="text-forge-1 text-forge-text-secondary">
        {t("Industry")}
        <select value={selected} onChange={(e) => setSelected(e.target.value)} className={`${inputClass} mt-1`}>
          {domainOptions.map((domain) => <option key={domain} value={domain}>{domain}</option>)}
        </select>
      </label>
      <button type="button" onClick={handleSubmit} disabled={submitting || selected === currentPrimaryDomain} className={quietButton}>
        {t(submitting ? "Saving…" : "Correct it")}
      </button>
      {taxonomyError && <p role="alert" className="w-full text-forge-1 text-forge-notsure">{t("The full list could not be loaded, so only a few industries are shown.")}</p>}
      {error && <p role="alert" className="w-full text-forge-1 text-forge-risk">{error}</p>}
    </div>
  );
}
