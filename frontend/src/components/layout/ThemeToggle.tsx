import { useLanguage } from "../../context/LanguageContext";
import { useTheme, type ThemeChoice } from "../../theme/ThemeProvider";

const OPTIONS: { id: ThemeChoice; label: string; icon: string }[] = [
  { id: "light", label: "Light theme", icon: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4" },
  { id: "dark", label: "Dark theme", icon: "M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z" },
  { id: "system", label: "Match my device", icon: "M4 5h16v11H4zM9 20h6M12 16v4" },
];

export function ThemeToggle() {
  const { t } = useLanguage();
  const { choice, setChoice } = useTheme();
  return (
    <div role="group" aria-label={t("Theme")} className="metal-panel flex shrink-0 rounded-full p-0.5">
      {OPTIONS.map((o) => (
        <button
          key={o.id}
          type="button"
          aria-pressed={choice === o.id}
          aria-label={t(o.label)}
          title={t(o.label)}
          onClick={() => setChoice(o.id)}
          className={`flex h-8 w-8 items-center justify-center rounded-full ${choice === o.id ? "metal-gold" : "text-forge-text-secondary hover:text-forge-text"}`}
        >
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d={o.icon} />
          </svg>
        </button>
      ))}
    </div>
  );
}
