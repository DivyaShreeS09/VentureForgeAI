import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";

export type ThemeChoice = "light" | "dark" | "system";
const STORAGE_KEY = "ventureforge-theme";

const ThemeContext = createContext<{ theme: "light" | "dark"; choice: ThemeChoice; setChoice: (choice: ThemeChoice) => void } | null>(null);

const systemQuery = () => window.matchMedia?.("(prefers-color-scheme: light)");

/** localStorage throws when the browser blocks site data; the theme then follows the system. */
function savedChoice(): ThemeChoice {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    return saved === "light" || saved === "dark" ? saved : "system";
  } catch {
    return "system";
  }
}

const resolve = (choice: ThemeChoice) => (choice === "system" ? (systemQuery()?.matches ? "light" : "dark") : choice);

function apply(choice: ThemeChoice) {
  const theme = resolve(choice);
  document.documentElement.setAttribute("data-theme", theme);
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "light" ? "#f3f3fa" : "#050506");
}

/** Holds the light, dark or system choice and writes it to <html data-theme>. index.html applies
 * the saved choice before the first paint, so a reload does not flash the other theme. */
export function ThemeProvider({ children }: { children: ReactNode }) {
  const [choice, setState] = useState<ThemeChoice>(savedChoice);
  const [theme, setTheme] = useState(() => resolve(choice));

  useEffect(() => {
    apply(choice);
    setTheme(resolve(choice));
    if (choice !== "system") return;
    const query = systemQuery();
    const follow = () => {
      apply("system");
      setTheme(resolve("system"));
    };
    query?.addEventListener("change", follow);
    return () => query?.removeEventListener("change", follow);
  }, [choice]);

  useEffect(() => {
    const onVisibility = () => document.documentElement.toggleAttribute("data-idle", document.hidden);
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, []);

  const setChoice = useCallback((next: ThemeChoice) => {
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // The choice still applies to this visit.
    }
    const update = () => {
      apply(next);
      flushSync(() => setState(next));
    };
    if (document.startViewTransition) document.startViewTransition(update);
    else update();
  }, []);

  const value = useMemo(() => ({ theme, choice, setChoice }), [theme, choice, setChoice]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  const value = useContext(ThemeContext);
  if (!value) throw new Error("useTheme must be used within ThemeProvider");
  return value;
}

/** For canvases, which cannot read CSS variables. Rendered on its own (as in tests) a canvas is dark. */
export function useIsDark(): boolean {
  return useContext(ThemeContext)?.theme !== "light";
}

/** The backdrop of the 3D studios. */
export function useStageColour(): string {
  return useIsDark() ? "#141315" : "#e8e7f0";
}
