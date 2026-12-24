import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { useCurrentVenture } from "../app/currentVenture";
import { PLACES, placeUrl } from "../app/places";
import { useOptionalAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { useMotionTier } from "../motion/transitions";
import * as api from "../services/api";
import type { VentureSummary } from "../types/assistant";
import { Icon } from "./Icon";

export interface CommandCapsuleSection {
  id: string;
  label: string;
}

// The search and command palette (Ctrl+K or ⌘K), mounted once in RootLayout. Pages register their sections
// with `useRegisterCommandSections` so the palette can jump to them.
const SectionsContext = createContext<{
  sections: CommandCapsuleSection[];
  setSections: (sections: CommandCapsuleSection[]) => void;
  currentSectionId: string | null;
  setCurrentSectionId: (id: string | null) => void;
  expanded: boolean;
  setExpanded: (expanded: boolean) => void;
} | null>(null);

export function CommandCapsuleProvider({ children }: { children: ReactNode }) {
  const [sections, setSections] = useState<CommandCapsuleSection[]>([]);
  const [currentSectionId, setCurrentSectionId] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);
  const value = useMemo(() => ({ sections, setSections, currentSectionId, setCurrentSectionId, expanded, setExpanded }), [sections, currentSectionId, expanded]);
  return <SectionsContext.Provider value={value}>{children}</SectionsContext.Provider>;
}

/** Opens the search from a visible control; Ctrl+K does the same. */
export function useCommandCapsule() {
  const setExpanded = useContext(SectionsContext)?.setExpanded;
  return useMemo(() => ({ open: () => setExpanded?.(true) }), [setExpanded]);
}

/** The registered section now in view, for a page that lists its own contents. */
export const useCurrentSection = () => useContext(SectionsContext)?.currentSectionId ?? null;

/** Called by a page that wants the docked capsule to show its real, in-view sections.
 * Registers on mount, clears on unmount — so navigating away automatically un-docks the
 * capsule everywhere else. The docked pill itself only ever appears once one of these
 * sections has actually scrolled into view (see the IntersectionObserver in
 * `CommandCapsule` below) — registering early (e.g. on initial mount, before the founder
 * has scrolled anywhere near the section) must never make the pill appear early too. */
export function useRegisterCommandSections(sections: CommandCapsuleSection[]) {
  const ctx = useContext(SectionsContext);
  if (!ctx) throw new Error("useRegisterCommandSections must be used within CommandCapsuleProvider");
  const { setSections } = ctx;
  const key = sections.map((s) => s.id).join("|");

  useEffect(() => {
    setSections(sections);
    return () => setSections([]);
    // `sections` is intentionally represented by `key` here — the caller passes a new
    // array identity on every render, but the registration only needs to change when
    // the actual set of section ids changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, setSections]);
}

interface Command {
  id: string;
  label: string;
  onSelect: () => void;
}

export function CommandCapsule() {
  const ctx = useContext(SectionsContext);
  if (!ctx) throw new Error("CommandCapsule must be used within CommandCapsuleProvider");
  const { sections, currentSectionId, setCurrentSectionId, expanded, setExpanded } = ctx;
  const { t } = useLanguage();
  const signedIn = useOptionalAuth()?.status === "authenticated";
  const current = useCurrentVenture();
  const [ventures, setVentures] = useState<VentureSummary[]>([]);
  const [query, setQuery] = useState("");

  const navigate = useNavigate();
  const [highlighted, setHighlighted] = useState(0);
  // A tall first section counts as in view before any scrolling, which would put the pill over its
  // text; so the pill also waits for a real scroll.
  const [hasScrolled, setHasScrolled] = useState(false);
  const transition = useMotionTier("scene");
  const microTransition = useMotionTier("micro");

  const jumpTo = useCallback((id: string) => {
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, []);

  useEffect(() => {
    if (!expanded) return;
    setQuery("");
    setHighlighted(0);
    if (signedIn) void api.listVentures().then(setVentures, () => undefined);
  }, [expanded, signedIn]);

  const commands = useMemo<Command[]>(() => {
    const go = (id: string, label: string, to: string) => ({ id, label, onSelect: () => navigate(to) });
    const all = [
      ...sections.map((s) => ({ id: s.id, label: s.label, onSelect: () => jumpTo(s.id) })),
      ...(signedIn && current ? PLACES.map((p) => go(p.id, `${current.name}: ${t(p.label)}`, placeUrl(current.id, p))) : []),
      ...ventures.map((v) => go(v.id, v.name, `/ventures/${v.id}/plan`)),
      ...(signedIn ? [go("home", t("Home"), "/home"), go("ventures", t("My ventures"), "/ventures"), go("network", t("Network"), "/network"), go("account", t("Account"), "/account")] : []),
      go("cmd-new", t("Start a new analysis"), "/new/idea"),
      go("cmd-history", t("Open a previous venture"), "/history"),
    ];
    const words = query.trim().toLowerCase().split(/\s+/);
    return all.filter((c) => words.every((w) => c.label.toLowerCase().includes(w)));
  }, [sections, jumpTo, navigate, signedIn, current, ventures, query, t]);

  // Tracks the section in view. Nothing is assumed on registration: the pill waits until the
  // observer has seen a section.
  useEffect(() => {
    if (sections.length === 0) {
      setCurrentSectionId(null);
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((e) => e.isIntersecting)
          .sort((a, b) => b.intersectionRatio - a.intersectionRatio);
        if (visible[0]) setCurrentSectionId(visible[0].target.id);
      },
      { rootMargin: "-20% 0px -70% 0px" },
    );
    for (const section of sections) {
      const el = document.getElementById(section.id);
      if (el) observer.observe(el);
    }
    return () => {
      observer.disconnect();
      setCurrentSectionId(null);
    };
  }, [sections, setCurrentSectionId]);

  useEffect(() => {
    function onScroll() {
      setHasScrolled(window.scrollY > 80);
    }
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setExpanded(!expanded);
      } else if (e.key === "Escape" && expanded) {
        setExpanded(false);
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [expanded, setExpanded]);

  function onListKeyDown(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setHighlighted((i) => Math.min(i + 1, commands.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setHighlighted((i) => Math.max(i - 1, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      commands[highlighted]?.onSelect();
      setExpanded(false);
    }
  }

  const currentLabel = sections.find((s) => s.id === currentSectionId)?.label;

  return (
    <>
      {currentSectionId && !expanded && hasScrolled && (
        <motion.button
          type="button"
          onClick={() => {
            setExpanded(true);
          }}
          whileHover={{ y: -2 }}
          transition={microTransition}
          className="xl:hidden print:hidden fixed bottom-6 left-1/2 z-40 -translate-x-1/2 rounded-full border border-forge-surface-border bg-forge-surface-1/70 px-4 py-2 text-forge-2 text-forge-warm backdrop-blur-md shadow-forge-1 transition-[border-color,box-shadow] duration-200 hover:border-forge-text/[.28] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-forge-accent"
        >
          {currentLabel ?? "Jump to…"}
        </motion.button>
      )}

      <AnimatePresence>
        {expanded && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={transition}
            className="fixed inset-0 z-50 flex items-start justify-center bg-forge-canvas/[.6] pt-28 backdrop-blur-sm"
            onClick={() => setExpanded(false)}
          >
            <motion.div
              onClick={(e) => e.stopPropagation()}
              initial={{ opacity: 0, scale: 0.98 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.98 }}
              transition={transition}
              className="metal-panel mx-4 w-full max-w-xl overflow-hidden rounded-forge-lg"
            >
              <div className="flex items-center gap-3 border-b border-forge-surface-border px-4">
                <Icon name="search" className="h-5 w-5 text-forge-gold" />
                <input
                  type="text"
                  role="combobox"
                  aria-expanded="true"
                  aria-controls="command-list"
                  aria-activedescendant={commands[highlighted] ? `command-${commands[highlighted].id}` : undefined}
                  aria-label={t("Search ventures and pages")}
                  placeholder={t("Search ventures and pages")}
                  // The palette is opened by a deliberate keypress or click, and is useless without focus.
                  // eslint-disable-next-line jsx-a11y/no-autofocus
                  autoFocus
                  value={query}
                  onChange={(e) => { setQuery(e.target.value); setHighlighted(0); }}
                  onKeyDown={onListKeyDown}
                  className="h-14 w-full bg-transparent text-forge-3 text-forge-text outline-none placeholder:text-forge-text-tertiary"
                />
              </div>
              {commands.length === 0 && <p className="p-4 text-forge-2 text-forge-text-secondary">{t("Nothing matches your search.")}</p>}
              <div id="command-list" role="listbox" aria-label="Jump to a section" className="max-h-[50vh] overflow-y-auto p-2">
              {commands.map((command, i) => (
                <div
                  key={command.id}
                  id={`command-${command.id}`}
                  role="option"
                  aria-selected={i === highlighted}
                  // The input keeps the focus; this handler only covers focus moved here by a script.
                  tabIndex={-1}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      command.onSelect();
                      setExpanded(false);
                    }
                  }}
                  onMouseEnter={() => setHighlighted(i)}
                  onClick={() => {
                    command.onSelect();
                    setExpanded(false);
                  }}
                  className={`cursor-pointer rounded-forge-sm px-3 py-2 text-forge-3 ${
                    i === highlighted ? "bg-forge-accent/[.16] text-forge-text" : "text-forge-text-secondary"
                  }`}
                >
                  {command.label}
                </div>
              ))}
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
