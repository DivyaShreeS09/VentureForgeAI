import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

export type Language = "en" | "ta" | "te" | "hi";

interface LanguageContextType {
  language: Language;
  setLanguage: (language: Language) => void;
  t: (key: string, variables?: Record<string, string | number>) => string;
}

type Dictionaries = typeof import("./translations").translations;
let dictionaries: Dictionaries | undefined;

/** The interface is written in English; the other languages are fetched the first time one is used. */
export async function loadTranslations(): Promise<void> {
  dictionaries ??= (await import("./translations")).translations;
}

const LanguageContext = createContext<LanguageContextType | undefined>(undefined);

function savedLanguage(): Language {
  const saved = localStorage.getItem("ventureforge-language");
  return saved === "ta" || saved === "te" || saved === "hi" ? saved : "en";
}

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, show] = useState<Language>(savedLanguage);
  const [ready, setReady] = useState(() => language === "en" || dictionaries !== undefined);

  // A reader who left in Hindi should not see the page flash in English first.
  useEffect(() => {
    if (!ready) void loadTranslations().catch(() => undefined).then(() => setReady(true));
  }, [ready]);

  // Screen readers choose a voice, and the styles a line height, from the page language.
  useEffect(() => { document.documentElement.lang = language; }, [language]);

  const setLanguage = (next: Language) => {
    localStorage.setItem("ventureforge-language", next);
    if (next === "en" || dictionaries) show(next);
    else void loadTranslations().catch(() => undefined).then(() => show(next));
  };

  const t = (key: string, variables: Record<string, string | number> = {}): string => {
    const value = (language === "en" ? undefined : dictionaries?.[language][key]) ?? key;
    return value.replace(/\{(\w+)\}/g, (match, name) => (variables[name] === undefined ? match : String(variables[name])));
  };

  return <LanguageContext.Provider value={{ language, setLanguage, t }}>{ready && children}</LanguageContext.Provider>;
}

export function useLanguage(): LanguageContextType {
  const context = useContext(LanguageContext);
  if (!context) throw new Error("useLanguage must be used inside LanguageProvider");
  return context;
}
