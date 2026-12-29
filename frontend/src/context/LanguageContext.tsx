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
  const [words, server] = await Promise.all([import("./translations"), import("./serverTranslations")]);
  sentences ??= server.SERVER_ROWS.map(([en, hi, ta, te]) => ({ match: new RegExp(`^${en.replace(/[.*+?^$()|[\]\\]/g, "\\$&").replace(/\{\d\}/g, "(.+?)")}$`), hi, ta, te }));
  dictionaries ??= words.translations;
}

/** A sentence the server wrote around names and figures, with each part put into its place. */
function serverSentence(text: string, language: Exclude<Language, "en">, translate: (part: string) => string): string | undefined {
  for (const row of sentences ?? []) {
    const parts = row.match.exec(text);
    if (parts) return row[language].replace(/\{(\d)\}/g, (_, n: string) => translate(parts[Number(n)]));
  }
  // A list of reasons ends each title with a full stop.
  return text.endsWith(".") ? serverSentence(text.slice(0, -1), language, translate)?.concat(".") : undefined;
}

let sentences: { match: RegExp; hi: string; ta: string; te: string }[] | undefined;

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
    const value = (language === "en" ? undefined : dictionaries?.[language][key] ?? serverSentence(key, language, t)) ?? key;
    return value.replace(/\{(\w+)\}/g, (match, name) => (variables[name] === undefined ? match : String(variables[name])));
  };

  return <LanguageContext.Provider value={{ language, setLanguage, t }}>{ready && children}</LanguageContext.Provider>;
}

export function useLanguage(): LanguageContextType {
  const context = useContext(LanguageContext);
  if (!context) throw new Error("useLanguage must be used inside LanguageProvider");
  return context;
}
