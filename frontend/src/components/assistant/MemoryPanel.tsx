import { shortDate } from "../planning/ui";
import { useState } from "react";
import * as api from "../../services/api";
import { ApiError } from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import { Button } from "../../primitives/Button";
import type { Basis } from "../../types/planning";
import { BasisTag, basisLabel } from "../planning/BasisTag";
import type { Fact, MemoryChange, Provenance } from "../../types/assistant";

const BASIS: Record<Provenance, Basis> = {
  confirmed: "user", user_provided: "user", retrieved: "source", calculated: "calculation", ai_suggestion: "suggestion", assumption: "assumption",
};

const GROUPS: { title: string; hint: string; provenances: Provenance[] }[] = [
  { title: "What you told me", hint: "Facts from you. Edit anything that is wrong.", provenances: ["confirmed", "user_provided"] },
  {
    title: "Not verified yet",
    hint: "Assumptions and suggestions. Confirm the ones you agree with.",
    provenances: ["assumption", "ai_suggestion"],
  },
  { title: "Calculated or retrieved", hint: "Results computed from your numbers, or evidence with a source.", provenances: ["calculated", "retrieved"] },
];

export function humanizeKey(key: string): string {
  return key.replace(/_inr$/, " (₹)").replace(/_/g, " ");
}

function FactRow({
  fact,
  startupId,
  canWrite,
  onChanged,
}: {
  fact: Fact;
  startupId: string;
  canWrite: boolean;
  onChanged: () => void;
}) {
  const { t } = useLanguage();
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(fact.value);
  const [history, setHistory] = useState<Fact[] | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError && typeof err.detail === "string" ? err.detail : "That did not work. Try again.");
    } finally {
      setBusy(false);
    }
  }

  async function toggleHistory() {
    if (history) return setHistory(null);
    try {
      setHistory(await api.memoryHistory(startupId, fact.key));
    } catch {
      setError("Could not load the history.");
    }
  }

  return (
    <li className="rounded-forge-md metal-panel px-4 py-3">
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="text-forge-2 font-medium capitalize text-forge-text">{humanizeKey(fact.key)}</h3>
        <span className="shrink-0 text-forge-1 text-forge-text-tertiary">
          <BasisTag basis={BASIS[fact.provenance]} />
          {fact.version > 1 ? ` · v${fact.version}` : ""}
        </span>
      </div>
      {editing ? (
        <div className="mt-2">
          <label className="sr-only" htmlFor={`edit-${fact.key}`}>
            {t("New value for")} {humanizeKey(fact.key)}
          </label>
          <textarea
            id={`edit-${fact.key}`}
            value={value}
            rows={2}
            maxLength={2000}
            onChange={(e) => setValue(e.target.value)}
            className="w-full resize-none rounded-forge-sm border border-forge-text/[.12] bg-transparent px-3 py-2 text-forge-2 text-forge-text focus:border-forge-accent focus:outline-none"
          />
          <div className="mt-2 flex gap-2">
            <Button
              variant="secondary"
              disabled={busy || !value.trim() || value.trim() === fact.value}
              onClick={() =>
                void run(async () => {
                  await api.saveMemory(startupId, fact.key, value.trim());
                  setEditing(false);
                })
              }
            >
              {t("Save")}
            </Button>
            <Button variant="ghost" onClick={() => (setEditing(false), setValue(fact.value))}>
              {t("Cancel")}
            </Button>
          </div>
        </div>
      ) : (
        <p className="mt-1 whitespace-pre-wrap break-words text-forge-2 text-forge-text-secondary">{fact.value}</p>
      )}
      {fact.quote && !editing && (
        <p className="mt-1 text-forge-1 text-forge-text-tertiary">
          {t("From your words")}: “{fact.quote}”
        </p>
      )}
      {fact.source && !fact.quote && !editing && (
        <p className="mt-1 text-forge-1 text-forge-text-tertiary">
          {t("Source")}: {fact.source}
        </p>
      )}
      {error && (
        <p role="alert" className="mt-1 text-forge-1 text-forge-risk">
          {error}
        </p>
      )}
      {!editing && (
        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-forge-1">
          {canWrite && (
            <button className="underline underline-offset-4 text-forge-text-secondary hover:text-forge-text" onClick={() => setEditing(true)}>
              {t("Edit")}
            </button>
          )}
          {canWrite && fact.provenance !== "confirmed" && (
            <button
              disabled={busy}
              className="underline underline-offset-4 text-forge-text-secondary hover:text-forge-text"
              onClick={() => void run(() => api.confirmMemory(startupId, fact.key))}
            >
              {t("Confirm")}
            </button>
          )}
          <button className="underline underline-offset-4 text-forge-text-secondary hover:text-forge-text" onClick={() => void toggleHistory()}>
            {history ? t("Hide history") : t("History")}
          </button>
          {canWrite &&
            (confirmDelete ? (
              <span role="group" aria-label={t("Confirm delete")} className="flex items-center gap-2 text-forge-risk">
                {t("Delete permanently?")}
                <button
                  className="underline underline-offset-4"
                  disabled={busy}
                  onClick={() => void run(() => api.deleteMemory(startupId, fact.key))}
                >
                  {t("Yes, delete")}
                </button>
                <button className="underline underline-offset-4 text-forge-text-secondary" onClick={() => setConfirmDelete(false)}>
                  {t("Keep")}
                </button>
              </span>
            ) : (
              <button className="underline underline-offset-4 text-forge-text-secondary hover:text-forge-risk" onClick={() => setConfirmDelete(true)}>
                {t("Delete")}
              </button>
            ))}
        </div>
      )}
      {history && (
        <ol className="mt-2 space-y-1 border-l border-forge-text/[.12] pl-3 text-forge-1 text-forge-text-tertiary">
          {history.map((h) => (
            <li key={h.id}>
              v{h.version}: {h.value} ({t(basisLabel(BASIS[h.provenance]))}, {shortDate(h.created_at)})
              {canWrite && !h.is_current && (
                <button
                  className="ml-2 underline underline-offset-4 text-forge-text-secondary hover:text-forge-text"
                  disabled={busy}
                  aria-label={`${t("Restore")} v${h.version}`}
                  onClick={() =>
                    void run(async () => {
                      await api.restoreMemory(startupId, fact.key, h.version);
                      setHistory(null);
                    })
                  }
                >
                  {t("Restore")}
                </button>
              )}
            </li>
          ))}
        </ol>
      )}
    </li>
  );
}

/** Changes the assistant held back because the message did not say they were corrections. */
function PendingChanges({
  startupId,
  changes,
  canWrite,
  onChanged,
}: {
  startupId: string;
  changes: MemoryChange[];
  canWrite: boolean;
  onChanged: () => void;
}) {
  const { t } = useLanguage();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function decide(id: string, action: () => Promise<unknown>) {
    setBusy(id);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof ApiError && typeof err.detail === "string" ? err.detail : "That did not work. Try again.");
    } finally {
      setBusy(null);
      onChanged();
    }
  }

  return (
    <section aria-label={t("Needs your confirmation")} className="rounded-forge-md border border-forge-risk/40 px-4 py-3">
      <h2 className="text-forge-3 font-medium text-forge-text">{t("Needs your confirmation")}</h2>
      <p className="mb-2 text-forge-1 text-forge-text-tertiary">
        {t("You mentioned something different, but not as a correction. I kept the current value until you decide.")}
      </p>
      <ul className="space-y-3">
        {changes.map((c) => (
          <li key={c.id}>
            <h3 className="text-forge-2 font-medium capitalize text-forge-text">{humanizeKey(c.key)}</h3>
            <p className="text-forge-2 text-forge-text-secondary">
              {t("Current")}: {c.current_value}
            </p>
            <p className="text-forge-2 text-forge-text-secondary">
              {t("Suggested")}: {c.proposed_value}
            </p>
            {canWrite && (
              <div className="mt-1 flex gap-4 text-forge-1">
                <button
                  className="underline underline-offset-4 text-forge-text hover:text-forge-accent"
                  disabled={busy === c.id}
                  aria-label={`${t("Apply change")}: ${humanizeKey(c.key)}`}
                  onClick={() => void decide(c.id, () => api.applyMemoryChange(startupId, c.id))}
                >
                  {t("Apply change")}
                </button>
                <button
                  className="underline underline-offset-4 text-forge-text-secondary hover:text-forge-text"
                  disabled={busy === c.id}
                  aria-label={`${t("Keep current")}: ${humanizeKey(c.key)}`}
                  onClick={() => void decide(c.id, () => api.dismissMemoryChange(startupId, c.id))}
                >
                  {t("Keep current")}
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
      {error && (
        <p role="alert" className="mt-2 text-forge-1 text-forge-risk">
          {error}
        </p>
      )}
    </section>
  );
}

export function MemoryPanel({
  startupId,
  facts,
  changes = [],
  canWrite,
  onChanged,
}: {
  startupId: string;
  facts: Fact[];
  changes?: MemoryChange[];
  canWrite: boolean;
  onChanged: () => void;
}) {
  const { t } = useLanguage();
  const [topic, setTopic] = useState("");
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function add() {
    setError(null);
    try {
      await api.saveMemory(startupId, topic.trim(), value.trim());
      setTopic("");
      setValue("");
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError && typeof err.detail === "string" ? err.detail : "That did not work. Try again.");
    }
  }

  return (
    <div className="space-y-6">
      <p className="text-forge-2 text-forge-text-secondary">
        {t("Everything I remember about this venture. Nothing here is treated as a confirmed fact unless you said or confirmed it.")}
      </p>
      {changes.length > 0 && <PendingChanges startupId={startupId} changes={changes} canWrite={canWrite} onChanged={onChanged} />}
      {facts.length === 0 && <p className="text-forge-2 text-forge-text-tertiary">{t("Nothing is remembered yet. It fills in as you talk.")}</p>}
      {GROUPS.map((group) => {
        const rows = facts.filter((f) => group.provenances.includes(f.provenance));
        if (rows.length === 0) return null;
        return (
          <section key={group.title} aria-label={t(group.title)}>
            <h2 className="text-forge-3 font-medium text-forge-text">{t(group.title)}</h2>
            <p className="mb-2 text-forge-1 text-forge-text-tertiary">{t(group.hint)}</p>
            <ul className="space-y-2">
              {rows.map((f) => (
                <FactRow key={f.id} fact={f} startupId={startupId} canWrite={canWrite} onChanged={onChanged} />
              ))}
            </ul>
          </section>
        );
      })}
      {canWrite && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void add();
          }}
          className="space-y-2 border-t border-forge-text/[.12] pt-4"
          aria-label={t("Add something to remember")}
        >
          <h2 className="text-forge-3 font-medium text-forge-text">{t("Add something to remember")}</h2>
          <label className="block text-forge-1 text-forge-text-tertiary">
            {t("Topic")}
            <input
              value={topic}
              maxLength={60}
              onChange={(e) => setTopic(e.target.value)}
              placeholder={t("for example: rent")}
              className="mt-1 w-full rounded-forge-sm border border-forge-text/[.12] bg-transparent px-3 py-2 text-forge-2 text-forge-text focus:border-forge-accent focus:outline-none"
            />
          </label>
          <label className="block text-forge-1 text-forge-text-tertiary">
            {t("What to remember")}
            <input
              value={value}
              maxLength={2000}
              onChange={(e) => setValue(e.target.value)}
              className="mt-1 w-full rounded-forge-sm border border-forge-text/[.12] bg-transparent px-3 py-2 text-forge-2 text-forge-text focus:border-forge-accent focus:outline-none"
            />
          </label>
          {error && (
            <p role="alert" className="text-forge-1 text-forge-risk">
              {error}
            </p>
          )}
          <Button type="submit" variant="secondary" disabled={topic.trim().length < 2 || !value.trim()}>
            {t("Remember this")}
          </Button>
        </form>
      )}
    </div>
  );
}
