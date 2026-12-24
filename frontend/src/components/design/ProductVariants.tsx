import { useEffect, useState } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import type { ProductFigures, ProductVariantTable } from "../../types/product";
import { describeError, inr, quietButton } from "../planning/ui";

const label = (key: string) => key.replace(/-/g, " ");

/** Variants are other versions of the same product. Each is saved and edited on its own, and this
 * table puts their sizes, parts, materials and priced totals side by side. */
export function ProductVariants({ startupId, canWrite, openKey, mainSaved, version, onOpen, onUsed }: {
  startupId: string; canWrite: boolean; openKey: string | null; mainSaved: boolean; version: number;
  onOpen: (key: string | null) => void; onUsed: () => void;
}) {
  const { t } = useLanguage();
  const [table, setTable] = useState<ProductVariantTable | null>(null);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const reload = () => api.listProductVariants(startupId).then(setTable, (e) => setError(describeError(e)));
  useEffect(() => void reload(), [startupId, version]); // eslint-disable-line react-hooks/exhaustive-deps

  const create = async (copyOf?: string) => {
    setError(null);
    try {
      const made = await api.createProductVariant(startupId, name.trim(), copyOf);
      setName("");
      await reload();
      onOpen(made.key);
    } catch (e) {
      setError(describeError(e));
    }
  };
  const use = async (key: string) => {
    if (!window.confirm(t("Make this variant the main design? The current main design stays in its history."))) return;
    try {
      await api.useProductVariant(startupId, key);
      onUsed();
    } catch (e) {
      setError(describeError(e));
    }
  };

  const designs = table ? [
    ...(table.main ? [{ key: null, name: `${table.main.name} (${t("main")})`, figures: table.main }] : []),
    ...table.variants.map((v) => ({ key: v.key, name: label(v.key), figures: v })),
  ] : [];
  const rows: [string, (f: ProductFigures) => React.ReactNode][] = [
    ["Size (mm)", (f) => f.overall.join(" × ") || "—"],
    ["Parts", (f) => f.parts],
    ["Materials", (f) => f.materials.map((m) => t(m)).join(", ") || "—"],
    ["Priced total", (f) => <>{inr(f.total)}{f.missing_prices > 0 && <span className="text-forge-text-tertiary"> +{f.missing_prices} {t("unpriced")}</span>}</>],
    ["Problems", (f) => f.problems],
  ];

  if (!mainSaved) return <p className="text-forge-1 text-forge-text-tertiary">{t("Save the design first; then you can make variants of it.")}</p>;
  return (
    <div className="space-y-3">
      {error && <p role="alert" className="text-forge-risk">{error}</p>}
      {/* One column per design, so two designs fit beside each other in the narrow side panel. */}
      <div className="overflow-auto">
        <table className="w-full text-forge-1 [&_td]:py-1.5 [&_td]:pr-3 [&_td]:align-top [&_th]:py-1.5 [&_th]:pr-3 [&_th]:text-left [&_th]:align-top">
          <caption className="sr-only">{t("Variants side by side")}</caption>
          <thead>
            <tr>
              <th scope="col" className="text-forge-text-tertiary">{t("Design")}</th>
              {designs.map((d) => <th key={d.key} scope="col" className={`text-forge-2 font-semibold ${d.key === openKey ? "text-forge-accent" : "text-forge-text"}`}>{d.name}</th>)}
            </tr>
          </thead>
          <tbody>
            {rows.map(([title, value]) => (
              <tr key={title} className="border-t border-forge-text/10">
                <th scope="row" className="font-medium text-forge-text-tertiary">{t(title)}</th>
                {designs.map((d) => <td key={d.key}>{value(d.figures)}</td>)}
              </tr>
            ))}
            <tr className="border-t border-forge-text/10">
              <td />
              {designs.map((d) => (
                <td key={d.key} className="space-x-2">
                  {d.key !== openKey && <button type="button" className="min-h-[28px] underline" onClick={() => onOpen(d.key)}>{t("Open")}</button>}
                  {d.key && canWrite && <button type="button" className="min-h-[28px] underline" onClick={() => void use(d.key!)}>{t("Make main")}</button>}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
      {!table?.variants.length && <p className="text-forge-1 text-forge-text-tertiary">{t("No variants yet. A variant starts as a copy you can change without touching the main design.")}</p>}
      {canWrite && (
        <div className="flex flex-wrap items-end gap-2">
          <label className="grow text-forge-1 text-forge-text-secondary">{t("Variant name")}
            <input className="min-h-[44px] w-full rounded-forge-sm border border-forge-text/[.12] bg-transparent px-2 text-forge-2" value={name} maxLength={60} onChange={(e) => setName(e.target.value)} />
          </label>
          <button type="button" className={quietButton} disabled={!name.trim()} onClick={() => void create()}>{t("New variant from the main design")}</button>
          {openKey && <button type="button" className={quietButton} disabled={!name.trim()} onClick={() => void create(openKey)}>{t("New variant from the open one")}</button>}
        </div>
      )}
    </div>
  );
}
