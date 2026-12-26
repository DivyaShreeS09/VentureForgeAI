import { useEffect, useState } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import type { KeptSource } from "../../types/planning";
import { Panel } from "../../primitives/Workspace";
import { BasisTag } from "./BasisTag";
import { Notice, describeError, inputClass, quietButton } from "./ui";

/** The publications and patents kept for this venture. They are listed in its Blueprint. */
export function useSources(startupId: string) {
  const [items, setItems] = useState<KeptSource[]>([]);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let current = true;
    api.getSources(startupId).then((r) => current && setItems(r.items), (e) => current && setError(describeError(e)));
    return () => { current = false; };
  }, [startupId]);
  const save = async (next: KeptSource[]) => {
    setError(null);
    try {
      setItems((await api.saveSources(startupId, next)).items);
    } catch (e) {
      setError(describeError(e));
    }
  };
  return { items, error, save };
}
type Kept = ReturnType<typeof useSources>;

export function KeepButton({ kept, source }: { kept: Kept; source: Omit<KeptSource, "note"> }) {
  const { t } = useLanguage();
  const has = kept.items.some((x) => x.url === source.url);
  return (
    <button type="button" className={quietButton} aria-pressed={has} aria-label={`${t(has ? "Kept" : "Keep")}: ${source.title}`}
      onClick={() => void kept.save(has ? kept.items.filter((x) => x.url !== source.url) : [...kept.items, { ...source, note: "" }])}>
      {has ? `✓ ${t("Kept")}` : t("Keep")}
    </button>
  );
}

export function KeptSources({ kept, canWrite }: { kept: Kept; canWrite: boolean }) {
  const { t } = useLanguage();
  return (
    <>
      {kept.error && <Notice tone="error">{kept.error}</Notice>}
      {kept.items.length > 0 && (
        <Panel title={t("Kept for your Blueprint")} aside={<BasisTag basis="source" count={kept.items.length} />}>
          <ul className="divide-y divide-forge-text/10">
            {kept.items.map((s) => (
              <li key={s.url} className="grid items-center gap-2 py-3 text-forge-1 text-forge-text-secondary md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto]">
                <span className="min-w-0"><a href={s.url} target="_blank" rel="noreferrer" className="text-forge-2 text-forge-text underline underline-offset-4">{s.title}</a><span className="block">{[s.origin, s.year].filter(Boolean).join(" · ")}</span></span>
                {canWrite ? (
                  <input className={inputClass} defaultValue={s.note} maxLength={500} aria-label={`${t("What it tells you")}: ${s.title}`} placeholder={t("What it tells you")}
                    onBlur={(e) => e.target.value !== s.note && void kept.save(kept.items.map((x) => (x.url === s.url ? { ...x, note: e.target.value.trim() } : x)))} />
                ) : <span>{s.note}</span>}
                {canWrite && <button type="button" className="min-h-[44px] underline underline-offset-4" aria-label={`${t("Remove")}: ${s.title}`} onClick={() => void kept.save(kept.items.filter((x) => x.url !== s.url))}>{t("Remove")}</button>}
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </>
  );
}
