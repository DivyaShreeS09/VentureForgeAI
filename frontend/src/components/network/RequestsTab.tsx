import { useCallback, useEffect, useState } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import type { Feedback, NetMessage, NetRequest } from "../../types/network";
import type { VentureSummary } from "../../types/assistant";
import { describeError, inputClass, inr, primaryButton, quietButton } from "../planning/ui";
import { EmptyState, Loading, Pill } from "../../primitives/Workspace";
import { KIND_LABEL } from "./shared";
import { ReviewPack } from "./ReviewPack";

function Thread({ r, role, ventures, reload }: { r: NetRequest; role: string; ventures: VentureSummary[]; reload: () => void }) {
  const { t } = useLanguage();
  const [messages, setMessages] = useState<NetMessage[]>([]);
  const [feedback, setFeedback] = useState<Feedback[]>([]);
  const [body, setBody] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [price, setPrice] = useState("");
  const [lead, setLead] = useState("");
  const [note, setNote] = useState("");
  const [fb, setFb] = useState({ strengths: "", concerns: "", next_steps: "" });
  const [startup, setStartup] = useState("");
  const [versionStartup, setVersionStartup] = useState("");
  const [access, setAccess] = useState<"viewer" | "editor">("viewer");
  const owned = ventures.filter((v) => v.access === "owner");
  const load = useCallback(() => {
    void api.getMessages(r.id).then(setMessages, () => undefined);
    if (r.kind === "mentorship") void api.getFeedback(r.id).then(setFeedback, () => undefined);
  }, [r.id, r.kind]);
  useEffect(() => load(), [load]);
  const run = async (work: () => Promise<unknown>, ok: string) => {
    setMsg(null);
    try { await work(); setMsg(t(ok)); reload(); load(); } catch (e) { setMsg(describeError(e)); }
  };
  const received = r.direction === "received";
  const open = r.status === "pending" || r.status === "quoted";
  const sharable = r.status === "accepted" && ["collaboration", "mentorship", "research"].includes(r.kind) && role === "founder";
  const q = r.payload.quote;
  return (
    <div className="space-y-2 border-t border-forge-text/[.12] pb-3 pt-3">
      {r.message && <p className="whitespace-pre-wrap text-forge-text-secondary">{r.message}</p>}
      {r.kind === "quotation" && <p>{t("Item")}: {r.payload.item} × {r.payload.quantity ?? 1}</p>}
      {q && <p>{t("Quote")}: {inr(q.unit_price)} {t("each")}{q.lead_time_days != null && `, ${q.lead_time_days} ${t("days")}`}{q.delivery ? `, ${t("delivery")} ${inr(q.delivery)}` : ""}. <em>{t("Entered by the supplier; not verified.")}</em> {q.note}</p>}
      <div className="flex flex-wrap gap-2">
        {received && r.status === "pending" && r.kind !== "quotation" && <button type="button" className={primaryButton} onClick={() => run(() => api.respondRequest(r.id, "accept"), "Accepted.")}>{t("Accept")}</button>}
        {received && open && <button type="button" className={quietButton} onClick={() => run(() => api.respondRequest(r.id, "decline"), "Declined.")}>{t("Decline")}</button>}
        {!received && open && <button type="button" className={quietButton} onClick={() => run(() => api.respondRequest(r.id, "withdraw"), "Withdrawn.")}>{t("Withdraw")}</button>}
        {!received && r.kind === "quotation" && r.status === "quoted" && <button type="button" className={primaryButton} onClick={() => run(() => api.respondRequest(r.id, "accept"), "Quote accepted.")}>{t("Accept this quote")}</button>}
        <button type="button" className={quietButton} onClick={() => { if (window.confirm(t("Block this person? You will not see each other or be able to message."))) void run(() => api.blockPerson(r.other.user_id), "Blocked."); }}>{t("Block")}</button>
      </div>
      {received && r.kind === "quotation" && open && (
        <div className="grid gap-2 sm:grid-cols-4">
          <label className="text-forge-1 text-forge-text-secondary">{t("Unit price")}<input className={inputClass} type="number" min={0} value={price} onChange={(e) => setPrice(e.target.value)} /></label>
          <label className="text-forge-1 text-forge-text-secondary">{t("Lead time (days)")}<input className={inputClass} type="number" min={0} value={lead} onChange={(e) => setLead(e.target.value)} /></label>
          <label className="text-forge-1 text-forge-text-secondary sm:col-span-2">{t("Note")}<input className={inputClass} maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} /></label>
          <button type="button" className={quietButton} disabled={price === ""} onClick={() => run(() => api.quoteRequest(r.id, { unit_price: Number(price), lead_time_days: lead === "" ? null : Number(lead), note }), "Quote sent.")}>{t("Send quote")}</button>
        </div>
      )}
      {!received && r.kind === "quotation" && r.status === "accepted" && !r.payload.applied_version && (
        <div className="flex flex-wrap items-end gap-2">
          <label className="text-forge-1 text-forge-text-secondary">{t("Add to the procurement plan of")}
            <select className={inputClass} value={versionStartup} onChange={(e) => setVersionStartup(e.target.value)}><option value="">{t("Choose")}</option>{owned.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}</select></label>
          <button type="button" className={quietButton} disabled={!versionStartup} onClick={() => run(async () => api.quoteToProcurement(r.id, await api.procurementVersion(versionStartup)), "Added to your procurement plan as a new version. Prices and options already there are unchanged.")}>{t("Add as a procurement option")}</button>
        </div>
      )}
      {r.kind === "interest" && r.status === "accepted" && r.listing_id && !received && <ReviewPack requestId={r.id} />}
      {r.payload.applied_version != null && <p className="text-forge-text-secondary">{t("This quote is in the procurement plan.")}</p>}
      {sharable && (
        <div className="flex flex-wrap items-end gap-2">
          <label className="text-forge-1 text-forge-text-secondary">{`${t("Share a venture with")} ${r.other.name}`}
            <select className={inputClass} value={startup} onChange={(e) => setStartup(e.target.value)}><option value="">{t("Choose")}</option>{owned.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}</select></label>
          {r.kind !== "mentorship" && (
            <label className="text-forge-1 text-forge-text-secondary">{t("Access")}
              <select className={inputClass} value={access} onChange={(e) => setAccess(e.target.value as "viewer" | "editor")}><option value="viewer">{t("View only")}</option><option value="editor">{t("Can edit, for assigned work")}</option></select></label>
          )}
          <button type="button" className={quietButton} disabled={!startup} onClick={() => run(() => api.shareThroughRequest(r.id, startup, r.kind === "mentorship" ? "viewer" : access), "Shared. You can remove access any time from the venture's sharing settings.")}>{t("Share")}</button>
        </div>
      )}
      {r.kind === "mentorship" && (
        <div className="space-y-1">
          {feedback.map((f) => (
            <div key={f.id} className="rounded-forge-md bg-forge-text/[.05] p-3">
              <p><strong>{t("Strengths")}:</strong> {f.strengths}</p><p><strong>{t("Concerns")}:</strong> {f.concerns}</p><p><strong>{t("Next steps")}:</strong> {f.next_steps}</p>
              {!received ? (
                <label className="flex min-h-[44px] items-center gap-2"><input type="checkbox" checked={Boolean(f.acted_on_at)} onChange={(e) => void run(() => api.markFeedback(r.id, f.id, e.target.checked), e.target.checked ? "Marked as acted on." : "Marked as not yet acted on.")} />{t("I acted on this")}</label>
              ) : <p className="text-forge-1 text-forge-text-tertiary">{f.acted_on_at ? `${t("Acted on")} ${new Date(f.acted_on_at).toLocaleDateString()}` : t("Not marked as acted on yet")}</p>}
            </div>
          ))}
          {received && r.status === "accepted" && (
            <div className="grid gap-2">
              {(["strengths", "concerns", "next_steps"] as const).map((k) => <label key={k} className="text-forge-1 text-forge-text-secondary">{t(k === "next_steps" ? "Next steps" : k[0].toUpperCase() + k.slice(1))}<textarea className={`${inputClass} min-h-[44px]`} value={fb[k]} onChange={(e) => setFb({ ...fb, [k]: e.target.value })} /></label>)}
              <button type="button" className={quietButton} disabled={!fb.strengths && !fb.concerns && !fb.next_steps} onClick={() => run(async () => { await api.addFeedback(r.id, fb); setFb({ strengths: "", concerns: "", next_steps: "" }); }, "Feedback sent.")}>{t("Send feedback")}</button>
            </div>
          )}
        </div>
      )}
      <ul aria-label={t("Messages")} className="max-h-56 space-y-1 overflow-auto">
        {messages.map((m) => <li key={m.id} className={m.mine ? "text-right" : ""}><span className="inline-block rounded-forge-sm bg-forge-text/[.06] px-2 py-1">{m.body}</span> <span className="text-forge-1 text-forge-text-tertiary">{m.mine && m.read ? t("read") : ""}</span></li>)}
      </ul>
      {r.status !== "declined" && r.status !== "withdrawn" && (
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (body.trim()) void run(async () => { await api.sendMessage(r.id, body); setBody(""); }, "Sent."); }}>
          <input aria-label={t("Message")} placeholder={t("Message")} className={inputClass} value={body} maxLength={2000} onChange={(e) => setBody(e.target.value)} />
          <button type="submit" className={quietButton}>{t("Send")}</button>
        </form>
      )}
      {msg && <p role="status" className="text-forge-2 text-forge-text-secondary">{msg}</p>}
    </div>
  );
}

export function RequestsTab({ role, ventures, openId: linked = null }: { role: string; ventures: VentureSummary[]; openId?: string | null }) {
  const { t } = useLanguage();
  const [rows, setRows] = useState<NetRequest[] | null>(null);
  const [openId, setOpenId] = useState<string | null>(linked);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => api.listRequests().then(setRows, (e) => setError(describeError(e))), []);
  useEffect(() => void load(), [load]);
  if (!rows) return error ? <p role="alert" className="text-forge-risk">{error}</p> : <Loading />;
  if (!rows.length) return <EmptyState icon="chat">{t("No requests yet. Find people or listings in Discover.")}</EmptyState>;
  return (
    <ul aria-label={t("Requests")} className="space-y-2">
      {rows.map((r) => (
        <li key={r.id} className="rounded-forge-lg metal-panel px-5 py-2 text-forge-2">
          <button type="button" aria-expanded={openId === r.id} className="flex min-h-[44px] w-full flex-wrap items-center justify-between gap-2 text-left" onClick={() => setOpenId(openId === r.id ? null : r.id)}>
            <span><strong>{r.subject}</strong> · {t(KIND_LABEL[r.kind])} · {t(r.direction === "sent" ? "to" : "from")} {r.other.name}</span>
            <span className="flex items-center gap-2">{r.unread > 0 && <span className="text-forge-accent">{r.unread} {t("new")}</span>}<Pill tone={r.status === "accepted" ? "good" : "neutral"}>{t(r.status)}</Pill></span>
          </button>
          {openId === r.id && <Thread r={r} role={role} ventures={ventures} reload={() => void load()} />}
        </li>
      ))}
    </ul>
  );
}
