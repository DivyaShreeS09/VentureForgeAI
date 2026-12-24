import { useCallback, useEffect, useState } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import type { Listing } from "../../types/network";
import type { VentureSummary } from "../../types/assistant";
import { describeError, inputClass, primaryButton, quietButton } from "../planning/ui";
import { KIND_LABEL, PUBLISH, csv } from "./shared";
import { ReviewPackEditor } from "./ReviewPack";
import { EmptyState } from "../../primitives/Workspace";

const DETAILS: Record<string, { key: string; label: string }[]> = {
  supplier: [{ key: "specifications", label: "Specifications" }, { key: "price_note", label: "Price note (as you state it)" }, { key: "availability", label: "Availability" }, { key: "contact_note", label: "How to reach you after a request" }],
  research: [{ key: "commercialization", label: "Commercialisation interest" }, { key: "stage", label: "Stage of the work" }, { key: "publication_refs", label: "Related publications (titles or DOIs you wrote)" }],
  collaboration: [{ key: "commitment", label: "Time commitment" }, { key: "compensation", label: "Compensation or equity discussion (as you state it)" }],
  venture_summary: [{ key: "problem", label: "Problem" }, { key: "solution", label: "Solution" }, { key: "stage", label: "Stage" }, { key: "traction", label: "Traction (only what is real)" }, { key: "funding_ask", label: "Funding you are seeking" }],
};

/** The caller's own listings: publish, edit, archive. Venture summaries are written by the
 * founder; the venture itself stays private. */
export function ListingsTab({ role, ventures }: { role: string; ventures: VentureSummary[] }) {
  const { t } = useLanguage();
  const kinds = PUBLISH[role] ?? [];
  const [mine, setMine] = useState<Listing[]>([]);
  const [kind, setKind] = useState(kinds[0] ?? "");
  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [industries, setIndustries] = useState("");
  const [skills, setSkills] = useState("");
  const [location, setLocation] = useState("");
  const [details, setDetails] = useState<Record<string, string>>({});
  const [startup, setStartup] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [packFor, setPackFor] = useState<string | null>(null);
  const load = useCallback(() => api.myListings().then(setMine, (e) => setMsg(describeError(e))), []);
  useEffect(() => void load(), [load]);
  if (!kinds.length) return <p className="text-forge-2 text-forge-text-secondary">{t("Your role does not publish listings. Use Discover to find people and send requests, and Requests to answer them.")}</p>;
  const owned = ventures.filter((v) => v.access === "owner");
  const prefill = async (id: string) => {
    setStartup(id);
    if (!id) return;
    try {
      const d = await api.summaryDraft(id);
      setDetails((cur) => ({ ...d.details, ...cur }));
      setMsg(t(d.note));
    } catch (e) {
      setMsg(describeError(e));
    }
  };
  const publish = async () => {
    setMsg(null);
    try {
      await api.createListing({
        kind, title, summary, industries: csv(industries), skills: csv(skills), location,
        details: Object.fromEntries(Object.entries(details).filter(([, v]) => v.trim())),
        startup_id: kind === "venture_summary" ? startup : undefined,
      });
      setTitle(""); setSummary(""); setDetails({});
      await load();
      setMsg(t("Published."));
    } catch (e) {
      setMsg(describeError(e));
    }
  };
  const flip = async (l: Listing) => {
    try { await api.editListing(l.id, { status: l.status === "active" ? "archived" : "active" }); await load(); } catch (e) { setMsg(describeError(e)); }
  };
  return (
    <section aria-label={t("My listings")} className="space-y-3">
      <div className="grid gap-3 rounded-forge-lg metal-panel p-5 sm:grid-cols-2">
        <label className="text-forge-1 text-forge-text-secondary">{t("Type")}<select className={inputClass} value={kind} onChange={(e) => { setKind(e.target.value); setDetails({}); }}>{kinds.map((k) => <option key={k} value={k}>{t(KIND_LABEL[k])}</option>)}</select></label>
        {kind === "venture_summary" && (
          <label className="text-forge-1 text-forge-text-secondary">{t("Venture")}<select className={inputClass} value={startup} onChange={(e) => void prefill(e.target.value)}><option value="">{t("Choose")}</option>{owned.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}</select></label>
        )}
        <label className="text-forge-1 text-forge-text-secondary sm:col-span-2">{t("Title")}<input className={inputClass} value={title} maxLength={160} onChange={(e) => setTitle(e.target.value)} /></label>
        <label className="text-forge-1 text-forge-text-secondary sm:col-span-2">{t("Summary")}<textarea className={`${inputClass} min-h-[66px]`} maxLength={3000} value={summary} onChange={(e) => setSummary(e.target.value)} /></label>
        <label className="text-forge-1 text-forge-text-secondary">{t("Industries (comma separated)")}<input className={inputClass} value={industries} onChange={(e) => setIndustries(e.target.value)} /></label>
        <label className="text-forge-1 text-forge-text-secondary">{t(kind === "supplier" ? "Products and services (comma separated)" : "Skills wanted or offered (comma separated)")}<input className={inputClass} value={skills} onChange={(e) => setSkills(e.target.value)} /></label>
        <label className="text-forge-1 text-forge-text-secondary">{t("Location")}<input className={inputClass} value={location} onChange={(e) => setLocation(e.target.value)} /></label>
        {(DETAILS[kind] ?? []).map((d) => (
          <label key={d.key} className="text-forge-1 text-forge-text-secondary sm:col-span-2">{t(d.label)}<textarea className={`${inputClass} min-h-[44px]`} maxLength={1000} value={details[d.key] ?? ""} onChange={(e) => setDetails({ ...details, [d.key]: e.target.value })} /></label>
        ))}
      </div>
      {kind === "venture_summary" && <p className="text-forge-1 text-forge-text-tertiary">{t("Only the text above is shown to investors. Your venture's documents and name stay private.")}</p>}
      <div className="flex items-center gap-3">
        <button type="button" className={primaryButton} disabled={title.trim().length < 3 || (kind === "venture_summary" && !startup)} onClick={publish}>{t("Publish")}</button>
        {msg && <span role="status" className="text-forge-2 text-forge-text-secondary">{msg}</span>}
      </div>
      <h3 className="pt-3 text-forge-4 font-semibold tracking-tight text-forge-text">{t("Your listings")}</h3>
      {mine.length === 0 && <EmptyState icon="procurement">{t("You have not published anything.")}</EmptyState>}
      <ul className="space-y-2">
        {mine.map((l) => (
          <li key={l.id} className="space-y-2 rounded-forge-md metal-panel px-4 py-3 text-forge-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>{l.title} · {t(KIND_LABEL[l.kind])} · {t(l.status)}</span>
              <div className="flex flex-wrap gap-2">
                {l.kind === "venture_summary" && <button type="button" className={quietButton} aria-expanded={packFor === l.id} onClick={() => setPackFor(packFor === l.id ? null : l.id)}>{t("What investors may review")}</button>}
                {l.status !== "removed" && <button type="button" className={quietButton} onClick={() => void flip(l)}>{t(l.status === "active" ? "Archive" : "Reactivate")}</button>}
              </div>
            </div>
            {packFor === l.id && <ReviewPackEditor listingId={l.id} />}
          </li>
        ))}
      </ul>
    </section>
  );
}
