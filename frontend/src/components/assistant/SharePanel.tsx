import { useCallback, useEffect, useState } from "react";
import * as api from "../../services/api";
import { ApiError } from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import { Button } from "../../primitives/Button";
import type { Member } from "../../types/assistant";

const selectClass =
  "rounded-forge-sm border border-forge-text/[.12] bg-forge-surface-1 px-2 py-2 text-forge-2 text-forge-text focus:border-forge-accent focus:outline-none";

/** Owner-only: who else can open this venture. Viewers read memory; editors can also change it
 * and chat. Conversations always stay private to the person who had them. */
export function SharePanel({ startupId }: { startupId: string }) {
  const { t } = useLanguage();
  const [members, setMembers] = useState<Member[]>([]);
  const [email, setEmail] = useState("");
  const [access, setAccess] = useState<"viewer" | "editor">("viewer");
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const load = useCallback(async () => {
    try {
      setMembers(await api.listMembers(startupId));
    } catch {
      setMessage({ ok: false, text: "Could not load the people with access." });
    }
  }, [startupId]);

  useEffect(() => {
    void load();
  }, [load]);

  function reason(err: unknown): string {
    return err instanceof ApiError && typeof err.detail === "string" ? err.detail : "That did not work. Try again.";
  }

  async function share() {
    setMessage(null);
    try {
      await api.shareVenture(startupId, email.trim(), access);
      setEmail("");
      setMessage({ ok: true, text: "Access saved." });
      await load();
    } catch (err) {
      setMessage({ ok: false, text: reason(err) });
    }
  }

  async function change(member: Member, next: "viewer" | "editor") {
    setMessage(null);
    try {
      await api.shareVenture(startupId, member.email, next);
      await load();
    } catch (err) {
      setMessage({ ok: false, text: reason(err) });
    }
  }

  async function remove(member: Member) {
    setMessage(null);
    try {
      await api.revokeMember(startupId, member.user_id);
      setMessage({ ok: true, text: "Access removed." });
      await load();
    } catch (err) {
      setMessage({ ok: false, text: reason(err) });
    }
  }

  return (
    <div className="space-y-5">
      <p className="text-forge-2 text-forge-text-secondary">
        {t(
          "People you add must already have an account. Viewers can read this venture's memory. Editors can also change it and chat. Nobody can read your conversations.",
        )}
      </p>
      {members.length === 0 ? (
        <p className="text-forge-2 text-forge-text-tertiary">{t("Only you can open this venture.")}</p>
      ) : (
        <ul className="space-y-2" aria-label={t("People with access")}>
          {members.map((m) => (
            <li key={m.user_id} className="flex flex-wrap items-center justify-between gap-2 rounded-forge-md metal-panel px-4 py-3">
              <span className="min-w-0 text-forge-2 text-forge-text">
                {m.display_name}
                <span className="block truncate text-forge-1 text-forge-text-tertiary">{m.email}</span>
              </span>
              <span className="flex items-center gap-3">
                <label className="sr-only" htmlFor={`access-${m.user_id}`}>
                  {t("Access for")} {m.display_name}
                </label>
                <select
                  id={`access-${m.user_id}`}
                  value={m.access}
                  onChange={(e) => void change(m, e.target.value as "viewer" | "editor")}
                  className={selectClass}
                >
                  <option value="viewer">{t("Viewer")}</option>
                  <option value="editor">{t("Editor")}</option>
                </select>
                <button
                  className="text-forge-1 underline underline-offset-4 text-forge-text-secondary hover:text-forge-risk"
                  aria-label={`${t("Remove access for")} ${m.display_name}`}
                  onClick={() => void remove(m)}
                >
                  {t("Remove")}
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void share();
        }}
        className="space-y-2 border-t border-forge-text/[.12] pt-4"
      >
        <label className="block text-forge-1 text-forge-text-tertiary">
          {t("Their email")}
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="off"
            className="mt-1 w-full rounded-forge-sm border border-forge-text/[.12] bg-transparent px-3 py-2 text-forge-2 text-forge-text focus:border-forge-accent focus:outline-none"
          />
        </label>
        <label className="block text-forge-1 text-forge-text-tertiary">
          {t("Access")}
          <select value={access} onChange={(e) => setAccess(e.target.value as "viewer" | "editor")} className={`${selectClass} mt-1 block`}>
            <option value="viewer">{t("Viewer: can read")}</option>
            <option value="editor">{t("Editor: can read, change and chat")}</option>
          </select>
        </label>
        <Button type="submit" variant="secondary" disabled={!email.trim()}>
          {t("Share")}
        </Button>
      </form>
      {message && (
        <p role={message.ok ? "status" : "alert"} className={`text-forge-2 ${message.ok ? "text-forge-confirmed" : "text-forge-risk"}`}>
          {t(message.text)}
        </p>
      )}
    </div>
  );
}
