import { useLanguage, type Language } from "../../context/LanguageContext";

const languages: { code: Language; label: string }[] = [
  { code: "en", label: "English" },
  { code: "ta", label: "தமிழ்" },
  { code: "te", label: "తెలుగు" },
  { code: "hi", label: "हिन्दी" },
];

export function LanguageSelector() {
  const { language, setLanguage, t } = useLanguage();

  return (
    <select
      value={language}
      onChange={(event) => setLanguage(event.target.value as Language)}
      aria-label={t("Select language")}
      className="h-9 min-w-0 max-w-full rounded-full border border-forge-surface-border bg-forge-surface-1 px-2 text-forge-1 text-forge-text"
    >
      {languages.map((item) => (
        <option key={item.code} value={item.code}>
          {item.label}
        </option>
      ))}
    </select>
  );
}
