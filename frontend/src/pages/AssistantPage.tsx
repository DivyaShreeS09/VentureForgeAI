import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { setCurrentVenture } from "../app/currentVenture";
import * as api from "../services/api";
import { useLanguage } from "../context/LanguageContext";
import { Button } from "../primitives/Button";
import { ChatPanel } from "../components/assistant/ChatPanel";
import { MemoryPanel } from "../components/assistant/MemoryPanel";
import { SharePanel } from "../components/assistant/SharePanel";
import type { AssistantStatus, ConversationSummary, Fact, MemoryChange, Preferences, VentureSummary } from "../types/assistant";
import { Loading } from "../primitives/Workspace";

type Tab = "chat" | "memory" | "share";

const selectClass =
  "rounded-forge-sm border border-forge-text/[.12] bg-forge-surface-1 px-2 py-2 text-forge-2 text-forge-text focus:border-forge-accent focus:outline-none";

/** The conversational workspace for one venture: chat, the memory behind it and (for the owner)
 * sharing. On a wide screen chat sits beside the side panel; on a phone they are tabs.
 *
 * The page is exactly one screen tall so only the transcript scrolls. 3rem is the language
 * selector rendered above every page; the bottom padding keeps the composer clear of the
 * floating dock (which sits at bottom-24 on phones and bottom-4 from forge-sm up). */
export function AssistantPage() {
  const { startupId = "" } = useParams();
  const { t } = useLanguage();
  const [venture, setVenture] = useState<VentureSummary | null | undefined>(undefined);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [facts, setFacts] = useState<Fact[]>([]);
  const [changes, setChanges] = useState<MemoryChange[]>([]);
  const [online, setOnline] = useState<boolean | null>(null);
  const [offReason, setOffReason] = useState<AssistantStatus["reason"]>(null);
  const [model, setModel] = useState("");
  const [prefs, setPrefs] = useState<Preferences>({});
  const [tab, setTab] = useState<Tab>("chat");
  const [error, setError] = useState<string | null>(null);

  const canWrite = venture?.access === "owner" || venture?.access === "editor";

  const loadFacts = useCallback(async () => {
    try {
      const [list, held] = await Promise.all([api.listMemory(startupId), api.listMemoryChanges(startupId)]);
      setFacts(list);
      setChanges(held);
    } catch {
      setError("Could not load this venture's memory.");
    }
  }, [startupId]);

  const loadConversations = useCallback(async () => {
    const list = await api.listConversations(startupId);
    setConversations(list);
    return list;
  }, [startupId]);

  const checkAssistant = useCallback(async () => {
    try {
      const status = await api.getAssistantStatus();
      setOnline(status.available);
      setOffReason(status.reason ?? null);
      setModel(status.model);
    } catch {
      setOnline(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const all = await api.listVentures();
        const found = all.find((v) => v.id === startupId) ?? null;
        if (cancelled) return;
        setVenture(found);
        setCurrentVenture(found);
        if (!found) return;
        await loadFacts();
        const list = await loadConversations();
        if (cancelled) return;
        if (list.length > 0) setActiveId(list[0].id);
        else if (found.access !== "viewer") {
          const created = await api.createConversation(startupId);
          setConversations([created]);
          setActiveId(created.id);
        }
      } catch {
        if (!cancelled) setError("Could not open this venture. Check that the backend is running.");
      }
    })();
    void checkAssistant();
    void api.getPreferences().then(setPrefs, () => undefined);
    return () => {
      cancelled = true;
    };
  }, [startupId, loadFacts, loadConversations, checkAssistant]);

  async function newConversation() {
    const created = await api.createConversation(startupId);
    setConversations((c) => [created, ...c]);
    setActiveId(created.id);
    setTab("chat");
  }

  async function removeConversation() {
    if (!activeId) return;
    await api.deleteConversation(activeId);
    const list = await loadConversations();
    setActiveId(list[0]?.id ?? null);
  }

  async function savePrefs(next: Preferences) {
    setPrefs(next);
    try {
      await api.setPreferences(next);
    } catch {
      setError("Could not save your settings.");
    }
  }

  if (venture === undefined && !error) {
    return <main className="min-h-[100dvh] px-6 py-14"><Loading /></main>;
  }
  if (!venture) {
    return (
      <main className="mx-auto min-h-[100dvh] max-w-xl px-6 py-14 font-forge-sans">
        <h1 className="font-semibold tracking-tight text-forge-5 text-forge-text">{t("Venture not found")}</h1>
        <p role="alert" className="mt-2 text-forge-2 text-forge-text-secondary">
          {error ?? t("It may not exist, or it has not been shared with you.")}
        </p>
        <Link to="/ventures" className="mt-4 inline-block underline underline-offset-4 text-forge-text">
          {t("Back to my ventures")}
        </Link>
      </main>
    );
  }

  const tabs: { id: Tab; label: string; show: boolean }[] = [
    { id: "chat", label: "Chat", show: true },
    { id: "memory", label: "Memory", show: true },
    { id: "share", label: "Share", show: venture.access === "owner" },
  ];
  const side = tab === "chat" ? "memory" : tab;

  const sidePanel =
    side === "share" ? (
      <SharePanel startupId={startupId} />
    ) : (
      <MemoryPanel startupId={startupId} facts={facts} changes={changes} canWrite={!!canWrite} onChanged={loadFacts} />
    );

  return (
    <main className="flex h-[100dvh] w-full flex-col pt-14 font-forge-sans lg:pt-0">
      <header className="metal-bar relative z-30 flex min-h-[64px] flex-wrap items-center justify-between gap-x-3 border-b border-forge-surface-border px-4 py-1.5 lg:px-6">
        <div className="flex min-w-0 items-center gap-2">
          <Link to="/ventures" aria-label={t("My ventures")} title={t("My ventures")} className="-ml-2 grid h-11 w-9 shrink-0 place-items-center rounded-forge-md text-forge-4 text-forge-text-tertiary hover:text-forge-text">
            <span aria-hidden="true">‹</span>
          </Link>
          <h1 title={venture.name} className="truncate text-forge-4 font-bold tracking-tight first-letter:uppercase">{venture.name}</h1>
          <span className="hidden shrink-0 items-center gap-2 text-forge-3 text-forge-text-secondary lg:flex"><span aria-hidden="true" className="text-forge-gold">/</span>{t("Assistant")}</span>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-forge-1 text-forge-text-secondary">
          <Link to={`/ventures/${startupId}/plan`} className="metal-silver inline-flex min-h-[44px] items-center rounded-full px-4 font-medium">
            {t("Open venture")}
          </Link>
          <button
            type="button"
            aria-expanded={tab !== "chat"}
            onClick={() => setTab(tab === "chat" ? "memory" : "chat")}
            className="metal-silver hidden min-h-[44px] items-center rounded-full px-4 font-medium forge-md:inline-flex"
          >
            {t("Memory & sharing")}
          </button>
          <span role="status" title={model} className="inline-flex items-center gap-2 rounded-full bg-forge-text/[.06] px-3 py-1.5">
            <span aria-hidden="true" className={`h-2 w-2 rounded-full ${online ? "bg-forge-confirmed" : online === false ? "bg-forge-risk" : "bg-forge-text-tertiary"}`} />
            {online === null ? t(api.HOSTED ? "Checking the model…" : "Checking the local model…") : online ? t("Ready") : offReason === "off" ? t("AI switched off") : t(api.HOSTED ? "Model unavailable" : "Local model offline")}
          </span>
          {online === false && offReason !== "off" && (
            <Button variant="ghost" onClick={() => void checkAssistant()}>
              {t("Check again")}
            </Button>
          )}
          <details className="relative">
            <summary className="min-h-[44px] cursor-pointer list-none rounded-forge-sm px-3 py-3 underline underline-offset-4 focus-visible:outline focus-visible:outline-2 focus-visible:outline-forge-accent">
              {t("Settings")}
            </summary>
            <div className="absolute right-0 z-30 mt-1 w-64 space-y-3 rounded-forge-md border border-forge-text/[.12] bg-forge-surface-1 p-4 shadow-lg backdrop-blur-md">
              <label className="flex items-center justify-between gap-2">
                {t("Experience")}
                <select
                  className={selectClass}
                  value={prefs.experience ?? ""}
                  onChange={(e) => void savePrefs({ ...prefs, experience: (e.target.value || null) as Preferences["experience"] })}
                >
                  <option value="">{t("Not set")}</option>
                  <option value="beginner">{t("Beginner")}</option>
                  <option value="experienced">{t("Experienced")}</option>
                </select>
              </label>
              <label className="flex items-center justify-between gap-2">
                {t("Replies")}
                <select
                  className={selectClass}
                  value={prefs.length ?? "concise"}
                  onChange={(e) => void savePrefs({ ...prefs, length: e.target.value as Preferences["length"] })}
                >
                  <option value="concise">{t("Short")}</option>
                  <option value="detailed">{t("Detailed")}</option>
                </select>
              </label>
            </div>
          </details>
        </div>
      </header>
      <div className="flex min-h-0 flex-1 flex-col px-4 pb-4 sm:px-6">

      {error && (
        <p role="alert" className="mt-3 text-forge-2 text-forge-risk">
          {t(error)}
        </p>
      )}

      <div role="tablist" aria-label={t("Workspace")} className="mt-4 flex gap-2 forge-md:hidden">
        {tabs
          .filter((x) => x.show)
          .map((x) => (
            <button
              key={x.id}
              role="tab"
              aria-selected={tab === x.id}
              onClick={() => setTab(x.id)}
              className={`min-h-[44px] rounded-forge-md px-4 text-forge-2 ${tab === x.id ? "bg-forge-accent-2/20 text-forge-text" : "text-forge-text-secondary"}`}
            >
              {t(x.label)}
            </button>
          ))}
      </div>

      <div className="mt-4 flex min-h-0 flex-1 gap-6">
        <div className={`min-h-0 min-w-0 flex-1 gap-4 ${tab === "chat" ? "flex" : "hidden forge-md:flex"}`}>
          {/* Past conversations sit beside the chat on wide screens, as in a chat application. */}
          <nav aria-label={t("Conversations")} className="metal-panel hidden w-60 shrink-0 flex-col gap-2 rounded-forge-lg p-2 forge-md:flex">
            {canWrite && (
              <button type="button" onClick={() => void newConversation()} className="metal-gold min-h-[44px] shrink-0 rounded-forge-md px-3 text-forge-2 font-semibold">
                + {t("New conversation")}
              </button>
            )}
            <ul className="min-h-0 flex-1 space-y-1 overflow-y-auto">
              {conversations.map((c) => (
                <li key={c.id} className="group flex items-center">
                  <button
                    type="button"
                    aria-current={c.id === activeId ? "true" : undefined}
                    onClick={() => setActiveId(c.id)}
                    className={`min-h-[40px] min-w-0 flex-1 truncate rounded-forge-sm px-3 text-left text-forge-1 ${c.id === activeId ? "bg-forge-accent-2/20 font-medium text-forge-text" : "text-forge-text-secondary hover:bg-forge-text/[.06]"}`}
                  >
                    {c.title}
                  </button>
                  {c.id === activeId && (
                    <button type="button" aria-label={`${t("Delete conversation")}: ${c.title}`} title={t("Delete conversation")} onClick={() => void removeConversation()} className="ml-1 h-8 w-8 shrink-0 rounded-forge-sm text-forge-text-tertiary hover:text-forge-risk">
                      ×
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </nav>
          <div className="flex min-h-0 min-w-0 flex-1 flex-col ">
            <div className="mb-2 flex flex-wrap items-center gap-x-1 rounded-forge-md bg-forge-text/[.04] px-2 py-1 forge-md:hidden">
              {conversations.length > 0 && (
                <>
                  <label className="sr-only" htmlFor="conversation-picker">
                    {t("Conversation")}
                  </label>
                  <select id="conversation-picker" className={`${selectClass} max-w-full truncate`} value={activeId ?? ""} onChange={(e) => setActiveId(e.target.value)}>
                    {conversations.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.title}
                      </option>
                    ))}
                  </select>
                </>
              )}
              {canWrite && (
                <Button variant="ghost" className="whitespace-nowrap !px-3" onClick={() => void newConversation()}>
                  {t("New conversation")}
                </Button>
              )}
              {activeId && (
                <Button variant="ghost" className="whitespace-nowrap !px-3" onClick={() => void removeConversation()}>
                  {t("Delete conversation")}
                </Button>
              )}
            </div>
            {activeId ? (
              <div className="flex min-h-0 flex-1 flex-col px-1">
                <ChatPanel
                  key={activeId}
                  startupId={startupId}
                  conversationId={activeId}
                  canWrite={!!canWrite}
                  assistantOnline={online}
                  offReason={offReason}
                  onMemoryChanged={loadFacts}
                  onConversationChanged={() => void loadConversations()}
                />
              </div>
            ) : (
              <p className="py-10 text-center text-forge-2 text-forge-text-secondary">
                {t("You have view-only access to this venture. You can read its memory in the Memory tab.")}
              </p>
            )}
          </div>
        </div>

        <aside
          aria-label={t("Memory and sharing")}
          className={`min-h-0 w-full overflow-y-auto forge-md:w-[26rem] forge-md:shrink-0 ${tab === "chat" ? "hidden" : "block"}`}
        >
          <div role="tablist" aria-label={t("Side panel")} className="mb-3 hidden gap-1 rounded-forge-md bg-forge-text/[.06] p-1 forge-md:flex">
            {tabs
              .filter((x) => x.show && x.id !== "chat")
              .map((x) => (
                <button
                  key={x.id}
                  role="tab"
                  aria-selected={side === x.id}
                  onClick={() => setTab(x.id)}
                  className={`min-h-[44px] flex-1 rounded-forge-sm px-4 text-forge-2 ${side === x.id ? "bg-forge-accent/20 text-forge-text" : "text-forge-text-secondary hover:text-forge-text"}`}
                >
                  {t(x.label)}
                </button>
              ))}
          </div>
          <div className="rounded-forge-lg metal-panel p-3">{sidePanel}</div>
        </aside>
      </div>
      </div>
    </main>
  );
}
