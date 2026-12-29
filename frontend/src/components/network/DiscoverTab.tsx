import { useCallback, useEffect, useState } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import { useAuth } from "../../context/AuthContext";
import type { Listing, Profile } from "../../types/network";
import type { VentureSummary } from "../../types/assistant";
import { describeError, inputClass, primaryButton, quietButton } from "../planning/ui";
import { ASK, KIND_LABEL, LOOK_FOR, PUBLISH } from "./shared";
import { EmptyState } from "../../primitives/Workspace";

interface Target { listing?: Listing; person?: Profile; kind: string }

function RequestForm({ target, ventures, onDone }: { target: Target; ventures: VentureSummary[]; onDone: (m: string) => void }) {
  const { t } = useLanguage();
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [startup, setStartup] = useState("");
  const [item, setItem] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [error, setError] = useState<string | null>(null);
  const owned = ventures.filter((v) => v.access === "owner");
  const send = async () => {
    setError(null);
    try {
      await api.sendRequest({
        kind: target.kind,
        listing_id: target.listing?.id,
        recipient_id: target.listing ? undefined : target.person?.user_id,
        startup_id: startup || undefined,
        subject,
        message,
        payload: target.kind === "quotation" ? { item, quantity: Number(quantity) || 1 } : {},
      });
      onDone(t("Request sent."));
    } catch (e) {
      setError(describeError(e));
    }
  };
  return (
    <div className="space-y-2 rounded-forge-md border border-forge-accent p-3">
      <p className="font-medium text-forge-text">{t(KIND_LABEL[target.kind])} → {target.listing?.owner.name ?? target.person?.name}</p>
      <label className="block text-forge-1 text-forge-text-secondary">{t("Subject")}<input className={inputClass} value={subject} maxLength={160} onChange={(e) => setSubject(e.target.value)} /></label>
      <label className="block text-forge-1 text-forge-text-secondary">{t("Message")}<textarea className={`${inputClass} min-h-[66px]`} maxLength={3000} value={message} onChange={(e) => setMessage(e.target.value)} /></label>
      {(target.kind === "quotation" || target.kind === "mentorship") && (
        <label className="block text-forge-1 text-forge-text-secondary">{t(target.kind === "quotation" ? "Venture this is for" : "Venture (optional; nothing is shared until you choose to)")}
          <select className={inputClass} value={startup} onChange={(e) => setStartup(e.target.value)}><option value="">{t("None")}</option>{owned.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}</select>
        </label>
      )}
      {target.kind === "quotation" && (
        <div className="grid grid-cols-[1fr_6rem] gap-2">
          <label className="text-forge-1 text-forge-text-secondary">{t("Item you need")}<input className={inputClass} value={item} maxLength={120} onChange={(e) => setItem(e.target.value)} /></label>
          <label className="text-forge-1 text-forge-text-secondary">{t("Quantity")}<input className={inputClass} type="number" min={1} value={quantity} onChange={(e) => setQuantity(e.target.value)} /></label>
        </div>
      )}
      {error && <p role="alert" className="text-forge-risk">{error}</p>}
      <button type="button" className={quietButton} disabled={subject.trim().length < 3 || (target.kind === "quotation" && (!startup || !item.trim()))} onClick={send}>{t("Send request")}</button>
    </div>
  );
}

/** People and listings found by search, and the people whose profiles overlap with yours. */
export function DiscoverTab({ role, ventures, kind: initialKind = "", onOpen }: { role: string; ventures: VentureSummary[]; kind?: string; onOpen: (tab: "listings" | "profile") => void }) {
  const { t } = useLanguage();
  const { user } = useAuth();
  const [q, setQ] = useState("");
  const [kind, setKind] = useState(initialKind);
  const [industry, setIndustry] = useState("");
  const [location, setLocation] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [people, setPeople] = useState<Profile[] | null>(null);
  const [listings, setListings] = useState<Listing[] | null>(null);
  const [matches, setMatches] = useState<Profile[]>([]);
  const [note, setNote] = useState("");
  const [target, setTarget] = useState<Target | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [searched, setSearched] = useState(Boolean(initialKind));
  const search = useCallback(async () => {
    setSearched(Boolean(q || industry || location || kind || roleFilter));
    try {
      const [p, l] = await Promise.all([api.findPeople({ q, industry, location, role: roleFilter }), api.findListings({ q, industry, location, kind })]);
      setPeople(p);
      setListings(l);
    } catch (e) {
      setMsg(describeError(e));
    }
  }, [q, industry, location, kind, roleFilter]);
  useEffect(() => {
    void search();
    void api.getMatches().then((m) => { setMatches(m.matches); setNote(m.note); }, () => undefined);
    // Search once on opening; later searches use the button.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const personKind = (p: Profile) => (p.roles.includes("mentor") ? "mentorship" : p.roles.includes("researcher") ? "research" : "collaboration");
  const canAskPerson = (p: Profile) => role === "founder" ? p.roles.some((r) => ["mentor", "researcher", "collaborator"].includes(r)) : role === "collaborator" || role === "researcher";
  const done = (m: string) => { setTarget(null); setMsg(m); };
  return (
    <section aria-label={t("Discover")} className="space-y-3">
      <form className="grid gap-2 rounded-forge-lg metal-panel p-4 sm:grid-cols-3 xl:grid-cols-[1.6fr_1fr_1fr_1fr_1fr_auto] items-end" onSubmit={(e) => { e.preventDefault(); void search(); }}>
        <label className="text-forge-1 text-forge-text-secondary">{t("Search")}<input className={inputClass} value={q} onChange={(e) => setQ(e.target.value)} /></label>
        <label className="text-forge-1 text-forge-text-secondary">{t("Industry")}<input className={inputClass} value={industry} onChange={(e) => setIndustry(e.target.value)} /></label>
        <label className="text-forge-1 text-forge-text-secondary">{t("Location")}<input className={inputClass} value={location} onChange={(e) => setLocation(e.target.value)} /></label>
        <label className="text-forge-1 text-forge-text-secondary">{t("Listing type")}
          <select className={inputClass} value={kind} onChange={(e) => setKind(e.target.value)}><option value="">{t("All")}</option>{Object.keys(ASK).map((k) => <option key={k} value={k}>{t(KIND_LABEL[k])}</option>)}</select>
        </label>
        <label className="text-forge-1 text-forge-text-secondary">{t("Person's role")}
          <select className={inputClass} value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)}><option value="">{t("All")}</option>{(LOOK_FOR[role] ?? []).map((r) => <option key={r} value={r}>{t(r)}</option>)}</select>
        </label>
        <button type="submit" className={primaryButton}>{t("Search")}</button>
      </form>
      {msg && <p role="status" className="text-forge-2 text-forge-text-secondary">{msg}</p>}
      {target && <RequestForm target={target} ventures={ventures} onDone={done} />}
      {matches.length > 0 && (
        <div>
          <h3 className="pt-3 text-forge-4 font-semibold tracking-tight text-forge-text">{t("People who share something with you")}</h3>
          <p className="text-forge-1 text-forge-text-tertiary">{t(note || "Overlap in what you both typed in. Not a prediction.")}</p>
          <ul className="space-y-1">{matches.map((m) => <li key={m.user_id} className="text-forge-2"><strong>{m.name}</strong> ({m.roles.map((r) => t(r)).join(", ")}): {(m.reasons ?? []).join(" ")}</li>)}</ul>
        </div>
      )}
      <h3 className="pt-3 text-forge-4 font-semibold tracking-tight text-forge-text">{t("Listings")}</h3>
      {listings?.length === 0 && (searched
        ? <EmptyState icon="procurement">{t("No listing fits this search. Try fewer filters.")}</EmptyState>
        : <EmptyState icon="procurement" action={PUBLISH[role] && <button type="button" className={quietButton} onClick={() => onOpen("listings")}>{t("Add a listing")}</button>}>{t("Nobody has listed anything yet. Say what you need or offer, and people who join can find it.")}</EmptyState>)}
      {(listings?.length || people?.length) ? <p className="text-forge-1 text-forge-text-tertiary">{t("People typed these details in themselves. VentureForge has not checked them.")}</p> : null}
      <ul className="grid gap-3 xl:grid-cols-2">
        {listings?.map((l) => (
          <li key={l.id} className="flex flex-col rounded-forge-lg metal-panel p-4 text-forge-2">
            <h4 className="font-semibold tracking-tight text-forge-3 text-forge-text">{l.title}</h4>
            <p className="mt-0.5 text-forge-1 text-forge-text-tertiary">
              {t(KIND_LABEL[l.kind])} · {l.owner.name}
              {l.demonstration && <span className="ml-2 rounded bg-forge-notsure/20 px-1 text-forge-notsure">{t("Demonstration")}</span>}
            </p>
            <p className="mt-2 text-forge-text-secondary">{l.summary}</p>
            {Object.keys(l.details).length > 0 && (
              <dl className="mt-2 grid gap-x-3 gap-y-1 text-forge-1 sm:grid-cols-[auto_1fr]">
                {Object.entries(l.details).map(([k, v]) => (
                  <div key={k} className="contents">
                    <dt className="text-forge-text-tertiary">{t(k.charAt(0).toUpperCase() + k.slice(1).replace(/_/g, " "))}</dt>
                    <dd className="text-forge-text-secondary">{String(v)}</dd>
                  </div>
                ))}
              </dl>
            )}
            <p className="mt-2 text-forge-1 text-forge-text-tertiary">{[...l.industries, ...l.skills, l.location].filter(Boolean).join(" · ")}</p>
            <div className="mt-auto flex flex-wrap gap-2 pt-3">
              {l.owner.user_id === user?.id && <span className="text-forge-1 text-forge-text-tertiary">{t("Your listing. Others can send you a request about it.")}</span>}
              {canAnswer(role, l.kind) && l.owner.user_id !== user?.id && <button type="button" className={quietButton} onClick={() => setTarget({ listing: l, kind: ASK[l.kind] })}>{t(`Send ${KIND_LABEL[ASK[l.kind]].toLowerCase()} request`)}</button>}
              {role === "founder" && l.kind === "supplier" && l.owner.user_id !== user?.id && <button type="button" className={quietButton} onClick={() => void api.saveSupplier(l.id).then(() => setMsg(t("Saved to your suppliers.")), (e) => setMsg(describeError(e)))}>{t("Save supplier")}</button>}
              {l.owner.user_id !== user?.id && <button type="button" className={quietButton} onClick={() => { const r = window.prompt(t("What is wrong with this listing?")); if (r && r.length >= 3) void api.reportItem("listing", l.id, r).then(() => setMsg(t("Reported. A moderator will review it.")), (e) => setMsg(describeError(e))); }}>{t("Report")}</button>}
            </div>
          </li>
        ))}
      </ul>
      <h3 className="pt-3 text-forge-4 font-semibold tracking-tight text-forge-text">{t("People")}</h3>
      {people?.length === 0 && (searched
        ? <EmptyState icon="network">{t("No profile fits this search. Try fewer filters.")}</EmptyState>
        : <EmptyState icon="network" action={<button type="button" className={quietButton} onClick={() => onOpen("profile")}>{t("Complete my profile")}</button>}>{t("Nobody else has a public profile yet. Complete yours so that others can find you.")}</EmptyState>)}
      <ul className="grid gap-3 xl:grid-cols-2">
        {people?.map((p) => (
          <li key={p.user_id} className="relative rounded-forge-lg metal-panel p-4 pl-16 text-forge-2">
            <span aria-hidden="true" className="absolute left-4 top-4 flex h-9 w-9 items-center justify-center rounded-full bg-forge-accent/15 text-forge-accent">{p.name.trim().charAt(0).toUpperCase()}</span>
            <p><strong>{p.name}</strong> · {p.roles.map((r) => t(r)).join(", ")} {p.headline && `· ${p.headline}`}</p>
            <p className="text-forge-text-secondary">{p.bio}</p>
            <p className="text-forge-1 text-forge-text-tertiary">{[...p.skills, ...p.expertise, ...p.industries, p.location, p.availability].filter(Boolean).join(" · ")}</p>
            {p.publications.length > 0 && <ul className="list-disc pl-5 text-forge-text-secondary">{p.publications.map((q, i) => <li key={i}>{q.title}{q.year ? ` (${q.year})` : ""}{q.url && <> — <a className="underline" href={q.url} rel="noreferrer noopener" target="_blank">{t("link")}</a></>}</li>)}</ul>}
            {canAskPerson(p) && p.user_id !== user?.id && <button type="button" className={`${quietButton} mt-1`} onClick={() => setTarget({ person: p, kind: personKind(p) })}>{t(`Send ${KIND_LABEL[personKind(p)].toLowerCase()} request`)}</button>}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Whether this role may answer a listing of the given kind with a request. */
function canAnswer(role: string, kind: string): boolean {
  const senders: Record<string, string[]> = { collaboration: ["founder", "collaborator", "researcher"], research: ["founder", "collaborator", "researcher"], supplier: ["founder"], venture_summary: ["investor"] };
  return (senders[kind] ?? []).includes(role);
}
