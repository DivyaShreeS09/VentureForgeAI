import { useEffect, useState } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import type { Profile } from "../../types/network";
import { describeError, inputClass, primaryButton } from "../planning/ui";
import { csv } from "./shared";
import { Loading } from "../../primitives/Workspace";

const LISTS = ["skills", "expertise", "interests", "industries"] as const;

export function ProfileTab({ role }: { role: string }) {
  const { t } = useLanguage();
  const [p, setP] = useState<Profile | null>(null);
  const [lists, setLists] = useState<Record<string, string>>({});
  const [pubs, setPubs] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    void api.getProfile().then((x) => {
      setP(x);
      setLists(Object.fromEntries(LISTS.map((k) => [k, x[k].join(", ")])));
      setPubs(x.publications.map((q) => [q.title, q.url, q.year ?? ""].join(" | ")).join("\n"));
    }, (e) => setMsg(describeError(e)));
  }, []);
  if (!p) return msg ? <p role="alert" className="text-forge-risk">{msg}</p> : <Loading />;
  const set = (patch: Partial<Profile>) => setP({ ...p, ...patch });
  const save = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const publications = pubs.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => {
        const [title, url = "", year = ""] = l.split("|").map((x) => x.trim());
        return { title, url, year: year ? Number(year) : null };
      });
      const saved = await api.saveProfile({ ...p, ...Object.fromEntries(LISTS.map((k) => [k, csv(lists[k] ?? "")])), publications });
      setP(saved);
      setMsg(t("Saved."));
    } catch (e) {
      setMsg(describeError(e));
    } finally {
      setBusy(false);
    }
  };
  const text = (key: "headline" | "availability" | "location", label: string) => (
    <label className="text-forge-1 text-forge-text-secondary">{t(label)}
      <input className={inputClass} value={p[key]} maxLength={200} onChange={(e) => set({ [key]: e.target.value })} />
    </label>
  );
  return (
    <section aria-label={t("My profile")} className="space-y-4 rounded-forge-lg metal-panel p-5 sm:p-6">
      <p className="text-forge-1 text-forge-text-tertiary">{t("Everything here is what you typed. Nobody at VentureForge has verified it, and it is shown to others that way. Your email is never shown.")}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {text("headline", "Headline")}{text("location", "Location")}{text("availability", "Availability (for example 5 hours a week)")}
        {LISTS.map((k) => (
          <label key={k} className="text-forge-1 text-forge-text-secondary">{t(`${k[0].toUpperCase()}${k.slice(1)} (comma separated)`)}
            <input className={inputClass} value={lists[k] ?? ""} onChange={(e) => setLists({ ...lists, [k]: e.target.value })} />
          </label>
        ))}
        <label className="text-forge-1 text-forge-text-secondary sm:col-span-2">{t("About you")}
          <textarea className={`${inputClass} min-h-[88px]`} maxLength={2000} value={p.bio} onChange={(e) => set({ bio: e.target.value })} />
        </label>
        <label className="text-forge-1 text-forge-text-secondary sm:col-span-2">{t("Experience")}
          <textarea className={`${inputClass} min-h-[66px]`} maxLength={2000} value={p.experience} onChange={(e) => set({ experience: e.target.value })} />
        </label>
        <label className="text-forge-1 text-forge-text-secondary sm:col-span-2">{t("What you want from the network")}
          <textarea className={`${inputClass} min-h-[66px]`} maxLength={1000} value={p.objectives} onChange={(e) => set({ objectives: e.target.value })} />
        </label>
        {role === "researcher" && (
          <label className="text-forge-1 text-forge-text-secondary sm:col-span-2">{t("Publications you wrote, one per line: title | link | year")}
            <textarea className={`${inputClass} min-h-[88px]`} value={pubs} onChange={(e) => setPubs(e.target.value)} />
          </label>
        )}
      </div>
      <label className="flex min-h-[44px] items-center gap-2 text-forge-2"><input type="checkbox" checked={p.listed} onChange={(e) => set({ listed: e.target.checked })} />{t("Let other people find my profile")}</label>
      <div className="flex items-center gap-3">
        <button type="button" className={primaryButton} disabled={busy} onClick={save}>{t("Save profile")}</button>
        {msg && <span role="status" className="text-forge-2 text-forge-text-secondary">{msg}</span>}
      </div>
    </section>
  );
}
