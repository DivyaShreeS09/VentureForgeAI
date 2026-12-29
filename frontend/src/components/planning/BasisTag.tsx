import { useLanguage } from "../../context/LanguageContext";
import type { Basis } from "../../types/planning";

const BASIS: Record<Basis, { mark: string; label: string; means: string; tone: string }> = {
  calculation: { mark: "=", label: "Calculated", means: "Worked out from your saved figures by fixed arithmetic.", tone: "text-forge-confirmed" },
  source: { mark: "↗", label: "From a source", means: "Read from a named public source.", tone: "text-forge-confirmed" },
  user: { mark: "●", label: "You said this", means: "Recorded by you or your team. Nobody else has checked it.", tone: "text-forge-text-secondary" },
  unverified: { mark: "!", label: "Unverified claim", means: "Stated without anything that supports it.", tone: "text-forge-risk" },
  assumption: { mark: "?", label: "Assumption", means: "Believed, and still to be tested with real people.", tone: "text-forge-notsure" },
  suggestion: { mark: "✦", label: "Suggestion", means: "Written by the assistant or a planning rule. Not evidence.", tone: "text-forge-accent" },
  unknown: { mark: "○", label: "Not known yet", means: "Nothing is recorded.", tone: "text-forge-text-tertiary" },
};
export const BASES = Object.keys(BASIS) as Basis[];
export const basisLabel = (basis: Basis) => BASIS[basis].label;

/** Where a statement comes from. The word carries the meaning; the mark and colour only help. */
export function BasisTag({ basis, count }: { basis: Basis; count?: number }) {
  const { t } = useLanguage();
  const { mark, label, means, tone } = BASIS[basis];
  return (
    <span title={t(means)} className="inline-flex items-baseline gap-1.5 whitespace-nowrap text-forge-1 text-forge-text-secondary print:text-[8.5pt]">
      <span aria-hidden="true" className={`w-3 text-center font-bold ${tone}`}>{mark}</span>
      {t(label)}{count !== undefined && <span className="tabular-nums text-forge-text">{count}</span>}
    </span>
  );
}
