import {
  createContext,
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

// The search and command palette (Ctrl+K or ⌘K), mounted once in RootLayout.
const PaletteContext = createContext<{ expanded: boolean; setExpanded: (expanded: boolean) => void } | null>(null);

export function CommandCapsuleProvider({ children }: { children: ReactNode }) {
  const [expanded, setExpanded] = useState(false);
  const value = useMemo(() => ({ expanded, setExpanded }), [expanded]);
  return <PaletteContext.Provider value={value}>{children}</PaletteContext.Provider>;
}

/** Opens the search from a visible control; Ctrl+K does the same. */
export function useCommandCapsule() {
  const setExpanded = useContext(PaletteContext)?.setExpanded;
  return useMemo(() => ({ open: () => setExpanded?.(true) }), [setExpanded]);
}

interface Command {
  id: string;
  label: string;
  onSelect: () => void;
}

export function CommandCapsule() {
  const ctx = useContext(PaletteContext);
  if (!ctx) throw new Error("CommandCapsule must be used within CommandCapsuleProvider");
  const { expanded, setExpanded } = ctx;
  const { t } = useLanguage();
  const signedIn = useOptionalAuth()?.status === "authenticated";
  const current = useCurrentVenture();
  const [ventures, setVentures] = useState<VentureSummary[]>([]);
  const [query, setQuery] = useState("");

  const navigate = useNavigate();
  const [highlighted, setHighlighted] = useState(0);
  const transition = useMotionTier("scene");

  useEffect(() => {
    if (!expanded) return;
    setQuery("");
    setHighlighted(0);
    if (signedIn) void api.listVentures().then(setVentures, () => undefined);
  }, [expanded, signedIn]);

  const commands = useMemo<Command[]>(() => {
    const go = (id: string, label: string, to: string) => ({ id, label, onSelect: () => navigate(to) });
    const all = [
      ...(signedIn && current ? PLACES.map((p) => go(p.id, `${current.name}: ${t(p.label)}`, placeUrl(current.id, p))) : []),
      ...ventures.map((v) => go(v.id, v.name, `/ventures/${v.id}/plan`)),
      ...(signedIn ? [go("home", t("Home"), "/home"), go("ventures", t("My ventures"), "/ventures"), go("network", t("Network"), "/network"), go("account", t("Account"), "/account")] : []),
      go("cmd-new", t("Start a new analysis"), "/new/idea"),
      go("cmd-history", t("Open a previous venture"), "/history"),
    ];
    const words = query.trim().toLowerCase().split(/\s+/);
    return all.filter((c) => words.every((w) => c.label.toLowerCase().includes(w)));
  }, [navigate, signedIn, current, ventures, query, t]);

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

  return (
    <>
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
              <div id="command-list" role="listbox" aria-label={t("Search results")} className="max-h-[50vh] overflow-y-auto p-2">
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
