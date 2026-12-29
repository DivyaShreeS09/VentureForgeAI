import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "../../services/api";
import { Orb } from "../brand/Orb";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import { Button } from "../../primitives/Button";
import type { AssistantStatus, Capability, ChatMessage, RunStep, StreamEvent, ToolRecord } from "../../types/assistant";
import { CapabilityList, RunDetails, RunNotes, progressLabel, } from "./RunDetails";
import { AnswerExtras } from "./AnswerExtras";
import { useGuide } from "../../hooks/useGuide";
import { RichText } from "./richText";
import { SpeakControls, VoiceInput } from "./Voice";
import { shortDate } from "../planning/ui";

const MAX_CHARS = 4000;

interface Live {
  text: string;
  tools: ToolRecord[];
  remembered: string[];
  steps: RunStep[];
  notes: string[];
}

/** A saved plan update or permanent deletion the assistant may only make with a yes. */
function Approval({ record, onDecide, busy }: { record: ToolRecord; onDecide?: (approve: boolean) => void; busy?: boolean }) {
  const { t } = useLanguage();
  if (record.status !== "needs_approval") return null;
  return (
    <div className="mt-3 rounded-forge-md border border-forge-accent/50 bg-forge-accent/[.07] px-4 py-3 text-forge-2">
      <p className="text-forge-text">
        {record.name === "update_finance" ? t("Save this change in your finance plan?") : (
          <>
            {t("The assistant wants to permanently delete")} <strong>{String(record.arguments.key ?? "")}</strong>{" "}
            {t("and its history. It will not do this unless you approve.")}
          </>
        )}
      </p>
      {onDecide && (
        <div className="mt-3 flex gap-3">
          <Button disabled={busy} onClick={() => onDecide(true)}>{t("Approve")}</Button>
          <Button variant="ghost" disabled={busy} onClick={() => onDecide(false)}>{t("Decline")}</Button>
        </div>
      )}
    </div>
  );
}

/** What the person wrote sits in a bubble; the assistant's answer is plain text on the page. */
function Bubble({ author, busy, children }: { author: "user" | "assistant"; busy?: boolean; children: React.ReactNode }) {
  if (author === "user") {
    return (
      <div className="mx-auto flex max-w-3xl justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-forge-text/[.09] px-4 py-3 text-forge-3 text-forge-text">{children}</div>
      </div>
    );
  }
  return (
    <div className="mx-auto flex max-w-3xl gap-4">
      <Orb className="hidden h-8 w-8 shrink-0 sm:block" busy={busy} />
      <div className="min-w-0 flex-1 text-forge-3 leading-relaxed text-forge-text">{children}</div>
    </div>
  );
}

/** Says what is actually wrong, and what still works without the model. */
function offMessage(reason: AssistantStatus["reason"]): string {
  if (reason === "off") return "The AI model is switched off on this site, so I cannot reply. Your plans, budgets, designs, checks and Blueprint do not need it and work as usual.";
  if (reason === "used_up") return "The free daily allowance of the AI model is used up. It starts again at 00:00 UTC. Everything except new answers works as usual.";
  return api.HOSTED
    ? "The AI model cannot be reached right now. Try again in a few minutes. Everything except new answers works as usual."
    : "The local model is not running, so I cannot reply right now. Your saved memory and conversations are still available.";
}

function errorText(err: unknown): string {
  if (err instanceof ApiError && typeof err.detail === "string") return err.detail;
  return "Something went wrong. Please try again.";
}

interface ChatPanelProps {
  /** Lets an answer link to the workspace that holds its result. */
  startupId?: string;
  conversationId: string;
  canWrite: boolean;
  assistantOnline: boolean | null;
  offReason?: AssistantStatus["reason"];
  onMemoryChanged: () => void;
  onConversationChanged: () => void;
}

export function ChatPanel({
  startupId,
  conversationId,
  canWrite,
  assistantOnline,
  offReason,
  onMemoryChanged,
  onConversationChanged,
}: ChatPanelProps) {
  const { t } = useLanguage();
  const guide = useGuide(startupId);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [changedAt, setChangedAt] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [pendingUser, setPendingUser] = useState<string | null>(null);
  const [live, setLive] = useState<Live | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [stopping, setStopping] = useState(false);
  const [deciding, setDeciding] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [capabilities, setCapabilities] = useState<Capability[]>([]);
  const abortRef = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);
  const sending = live !== null;

  const reload = useCallback(async () => {
    try {
      const detail = await api.getConversation(conversationId);
      setMessages(detail.messages);
      setChangedAt(detail.records_changed_at ?? null);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setLoaded(true);
    }
  }, [conversationId]);

  useEffect(() => {
    setLoaded(false);
    setMessages([]);
    setError(null);
    void reload();
    return () => abortRef.current?.abort();
  }, [reload]);

  useEffect(() => {
    api.listCapabilities().then(setCapabilities, () => undefined);
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "end" });
  }, [messages, live, pendingUser]);

  function send(text: string) {
    const trimmed = text.trim();
    if (!trimmed || sending) return Promise.resolve();
    setDraft("");
    return stream(trimmed, (onEvent, signal) => api.streamMessage(conversationId, trimmed, onEvent, signal));
  }

  function resume(runId: string) {
    if (sending) return Promise.resolve();
    return stream(null, (onEvent, signal) => api.resumeRun(conversationId, runId, onEvent, signal));
  }

  /** Runs one streamed turn, showing its steps live. `shown` is the user's text while it is not yet saved. */
  async function stream(
    shown: string | null,
    start: (onEvent: (event: StreamEvent) => void, signal: AbortSignal) => Promise<void>,
  ) {
    setError(null);
    setStopping(false);
    setPendingUser(shown);
    setLive({ text: "", tools: [], remembered: [], steps: [], notes: [] });
    const controller = new AbortController();
    abortRef.current = controller;

    const onEvent = (event: StreamEvent) => {
      if (event.type === "token") setLive((l) => l && { ...l, text: l.text + event.text });
      else if (event.type === "replace") setLive((l) => l && { ...l, text: event.text });
      else if (event.type === "tool") setLive((l) => l && { ...l, tools: [...l.tools, event.call] });
      else if (event.type === "step") setLive((l) => l && { ...l, steps: [...l.steps, event] });
      else if (event.type === "note") setLive((l) => l && { ...l, notes: [...l.notes, event.text] });
      else if (event.type === "memory") {
        setLive((l) => l && { ...l, remembered: [...l.remembered, ...event.facts.map((f) => f.key)] });
        onMemoryChanged();
      } else if (event.type === "proposals") onMemoryChanged();
      else if (event.type === "error") setError(event.message);
    };

    try {
      await start(onEvent, controller.signal);
    } catch (err) {
      if (!(err instanceof DOMException && err.name === "AbortError")) setError(errorText(err));
    } finally {
      abortRef.current = null;
      await reload();
      setLive(null);
      setPendingUser(null);
      onMemoryChanged();
      onConversationChanged();
    }
  }

  async function stop() {
    setStopping(true);
    try {
      await api.cancelTurn(conversationId); // the server ends the turn and keeps the partial reply
    } catch {
      abortRef.current?.abort();
    }
    // If the server does not answer, closing the connection also stops generation.
    window.setTimeout(() => abortRef.current?.abort(), 4000);
  }

  async function decide(callId: string, approve: boolean) {
    setDeciding(true);
    try {
      await api.decideApproval(conversationId, callId, approve);
      await reload();
      onMemoryChanged();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setDeciding(false);
    }
  }

  const last = messages[messages.length - 1];
  const asked = last?.role === "assistant" && last.content.trimEnd().endsWith("?");
  // The last answer given before a plan, budget or design was saved again.
  const outdated = changedAt ? messages.filter((m) => m.role === "assistant" && new Date(m.created_at) < new Date(changedAt)).pop()?.id : undefined;
  const empty = loaded && messages.length === 0 && !pendingUser;

  return (
    <section aria-label={t("Conversation")} className="flex min-h-0 flex-1 flex-col">
      <div role="log" aria-live="polite" aria-relevant="additions" className="min-h-0 flex-1 space-y-7 overflow-y-auto px-1 py-6">
        {empty && <Orb className="mx-auto h-40 w-40" />}
        {empty && (
          <p className="mx-auto max-w-2xl text-center text-forge-3 text-forge-text-secondary">
            {t("I can read what you have saved for this venture. Nothing in your plans changes until you approve it.")}
          </p>
        )}
        {empty && <CapabilityList capabilities={capabilities} guide={guide} onPick={canWrite && !sending ? (prompt) => void send(prompt) : undefined} />}
        {messages.map((m) => (
          <Fragment key={m.id}>
          <Bubble author={m.role}>
            {m.role === "assistant" ? <RichText text={m.content} /> : <p className="whitespace-pre-wrap">{m.content}</p>}
            {m.role === "assistant" && <AnswerExtras tools={m.tool_calls} startupId={startupId} />}
            {m.status === "cancelled" && (
              <p className="mt-2 text-forge-1 text-forge-text-tertiary">{t("Stopped before finishing.")}</p>
            )}
            {m.status === "error" && <p className="mt-2 text-forge-1 text-forge-risk">{t("This reply failed.")}</p>}
            {canWrite &&
              !sending &&
              m.run &&
              ["interrupted", "failed"].includes(m.run.status) &&
              m.id === messages[messages.length - 1]?.id && (
                <button
                  className="mt-2 underline underline-offset-4 text-forge-text hover:text-forge-accent"
                  onClick={() => void resume(m.run!.id)}
                >
                  {t("Resume")}
                </button>
              )}
            {m.tool_calls.map((record) => (
              <Approval key={record.call_id} record={record} busy={deciding} onDecide={canWrite ? (ok) => void decide(record.call_id, ok) : undefined} />
            ))}
            {m.run && <RunNotes notes={m.run.notes} />}
            {m.role === "assistant" && (
              <div className="mt-2 flex flex-wrap items-start gap-x-5 text-forge-1 text-forge-text-tertiary">
                {m.status !== "error" && m.content && <SpeakControls text={m.content} />}
                <RunDetails run={m.run} tools={m.tool_calls} />
              </div>
            )}
          </Bubble>
          {m.id === outdated && (
            <p role="note" className="mx-auto max-w-3xl rounded-forge-md border border-forge-notsure/50 px-4 py-2 text-forge-1 text-forge-text-secondary">
              {t("Your plan, budget or design was saved again after the answers above, on")} {shortDate(changedAt!)}. {t("Their figures and advice may be out of date. Ask again, or open the Blueprint for the current position.")}
            </p>
          )}
          </Fragment>
        ))}
        {pendingUser && (
          <Bubble author="user">
            <p className="whitespace-pre-wrap">{pendingUser}</p>
          </Bubble>
        )}
        {live && (
          <Bubble author="assistant" busy>
            {live.remembered.length > 0 && (
              <p className="mb-2 text-forge-1 text-forge-text-tertiary">
                {t("Remembered")}: {[...new Set(live.remembered)].join(", ")}
              </p>
            )}
            {live.text ? (
              <RichText text={live.text} />
            ) : (
              <p className="text-forge-text-secondary">{t(progressLabel(live.steps))}</p>
            )}
            <AnswerExtras tools={live.tools} />
            <RunNotes notes={live.notes} />
          </Bubble>
        )}
        <div ref={endRef} />
      </div>

      {error && (
        <p role="alert" className="mb-2 rounded-forge-md border border-forge-risk/40 px-4 py-2 text-forge-2 text-forge-risk">
          {error}
        </p>
      )}
      {assistantOnline === false && (
        <p role="status" className="mb-2 text-forge-1 text-forge-text-secondary">
          {t(offMessage(offReason))}
        </p>
      )}

      {api.HOSTED && canWrite && (
        <p className="mx-auto w-full max-w-3xl text-forge-1 text-forge-text-secondary">
          {t("In this online version a hosted AI model reads your messages. Please leave out confidential details.")}
        </p>
      )}
      {canWrite ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void send(draft);
          }}
          className="mx-auto w-full max-w-3xl pt-2"
        >
          <label htmlFor="assistant-message" className="sr-only">
            {t("Message")}
          </label>
          {/* One rounded composer: the message, then voice and actions on a single quiet row. */}
          <div className="metal-panel rounded-[22px]">
            <textarea
              id="assistant-message"
              value={draft}
              maxLength={MAX_CHARS}
              rows={2}
              disabled={sending}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void send(draft);
                }
              }}
              placeholder={t("Write a message. Enter sends, Shift+Enter adds a line.")}
              className="w-full resize-none rounded-t-forge-lg bg-transparent px-4 pb-1 pt-3 text-forge-3 text-forge-text placeholder:text-forge-text-tertiary focus:outline-none"
            />
            <div className="flex flex-wrap items-center justify-between gap-2 px-2 pb-2">
              <VoiceInput disabled={sending} onText={(said) => setDraft((d) => (d ? `${d} ${said}` : said).slice(0, MAX_CHARS))} />
              <div className="flex items-center gap-1">
                {asked && (
                  <Button type="button" variant="ghost" disabled={sending} onClick={() => void send("Skip that question for now, I am not sure yet.")}>
                    {t("Skip this question")}
                  </Button>
                )}
                {sending ? (
                  <Button type="button" variant="secondary" disabled={stopping} onClick={() => void stop()}>
                    {stopping ? t("Stopping…") : t("Stop")}
                  </Button>
                ) : (
                  <Button type="submit" disabled={!draft.trim()}>
                    {t("Send")}
                  </Button>
                )}
              </div>
            </div>
          </div>
        </form>
      ) : (
        <p className="border-t border-forge-text/[.12] pt-3 text-forge-2 text-forge-text-secondary">
          {t("You have view-only access to this venture, so you cannot start conversations.")}
        </p>
      )}
    </section>
  );
}
