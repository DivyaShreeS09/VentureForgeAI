import { useEffect, useState } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import type { KeptSource, SetAside } from "../../types/planning";
import { Panel } from "../../primitives/Workspace";
import { BasisTag } from "./BasisTag";
import { Notice, describeError, inputClass, quietButton } from "./ui";

const ABOUT = { "": "What it bears on", demand: "Whether people want it", price: "The price", design: "The design", rules: "Rules and permits", competition: "The competition" };
const STANCE = { "": "Not decided", supports: "Supports the plan", against: "Counts against it" };

/** The publications and patents kept for this venture. They are listed in its Blueprint. */
export function useSources(startupId: string) {
  const [items, setItems] = useState<KeptSource[]>([]);
  const [version, setVersion] = useState(0);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let current = true;
    api.getSources(startupId).then((r) => { if (current) { setItems(r.items); setVersion(r.version); } }, (e) => current && setError(describeError(e)));
    return () => { current = false; };
  }, [startupId]);
  const save = async (next: KeptSource[]) => {
    setError(null);
    try {
      const saved = await api.saveSources(startupId, next, version);
      setItems(saved.items);
      setVersion(saved.version);
    } catch (e) {
      setError(describeError(e));
    }
  };
  return { items, error, save };
}
type Kept = ReturnType<typeof useSources>;

export function KeepButton({ kept, source }: { kept: Kept; source: Omit<KeptSource, "note" | "bears_on" | "stance" | "kept_on"> }) {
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
  const change = (s: KeptSource, patch: Partial<KeptSource>) => void kept.save(kept.items.map((x) => (x.url === s.url ? { ...x, ...patch } : x)));
  return (
    <>
      {kept.error && <Notice tone="error">{kept.error}</Notice>}
      {kept.items.length > 0 && (
        <Panel title={t("Kept for your Blueprint")} aside={<BasisTag basis="source" count={kept.items.length} />}>
          <p className="text-forge-1 text-forge-text-tertiary">{t("A publication or patent can inform a decision. It does not show that customers will buy.")}</p>
          <ul className="divide-y divide-forge-text/10">
            {kept.items.map((s) => (
              <li key={s.url} className="grid items-center gap-2 py-3 text-forge-1 text-forge-text-secondary md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto]">
                <span className="min-w-0"><a href={s.url} target="_blank" rel="noreferrer" className="text-forge-2 text-forge-text underline underline-offset-4">{s.title}</a><span className="block">{[s.origin, s.year, s.kept_on && `${t("kept")} ${s.kept_on}`].filter(Boolean).join(" · ")}</span></span>
                {canWrite ? (
                  <span className="grid gap-2 sm:grid-cols-2">
                  <select className={inputClass} aria-label={`${t("What it bears on")}: ${s.title}`} value={s.bears_on ?? ""} onChange={(e) => change(s, { bears_on: e.target.value as KeptSource["bears_on"] })}>
                    {Object.entries(ABOUT).map(([id, name]) => <option key={id} value={id}>{t(name)}</option>)}
                  </select>
                  <select className={inputClass} aria-label={`${t("What it means for the plan")}: ${s.title}`} value={s.stance ?? ""} onChange={(e) => change(s, { stance: e.target.value as KeptSource["stance"] })}>
                    {Object.entries(STANCE).map(([id, name]) => <option key={id} value={id}>{t(name)}</option>)}
                  </select>
                  <input className={`${inputClass} sm:col-span-2`} defaultValue={s.note} maxLength={500} aria-label={`${t("What it tells you")}: ${s.title}`} placeholder={t("What it tells you")}
                    onBlur={(e) => e.target.value !== s.note && change(s, { note: e.target.value.trim() })} />
                  </span>
                ) : <span>{[s.bears_on && t(ABOUT[s.bears_on]), s.stance && t(STANCE[s.stance]), s.note].filter(Boolean).join(" · ")}</span>}
                {canWrite && <button type="button" className="min-h-[44px] underline underline-offset-4" aria-label={`${t("Remove")}: ${s.title}`} onClick={() => void kept.save(kept.items.filter((x) => x.url !== s.url))}>{t("Remove")}</button>}
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </>
  );
}

/** Which search words a result's title contains, so a loose match can be seen for what it is. */
export function Mentions({ words }: { words?: string[] }) {
  const { t } = useLanguage();
  if (!words) return null;
  return <p>{words.length ? `${t("Matches your words")}: ${words.join(", ")}` : t("Its title has none of your words; check that it fits before keeping it.")}</p>;
}

/** Results about another meaning of the words. They are listed, not hidden, so a wrong call shows. */
export function SetAsideList({ items }: { items?: SetAside[] }) {
  const { t } = useLanguage();
  if (!items?.length) return null;
  return (
    <details className="rounded-forge-md border border-forge-text/10 px-4 text-forge-1 text-forge-text-secondary">
      <summary className="min-h-[44px] cursor-pointer py-3">{items.length} {t("left out as being about something else")}</summary>
      <ul className="space-y-2 pb-3">
        {items.map((x) => <li key={x.url || x.title}><a className="text-forge-text underline underline-offset-4" href={x.url} target="_blank" rel="noreferrer">{x.title}</a> — {t(x.reason)}</li>)}
      </ul>
    </details>
  );
}
