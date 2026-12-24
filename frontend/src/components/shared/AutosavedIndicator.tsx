import { useLanguage } from "../../context/LanguageContext";

/** The small "Autosaved locally" line shown at the bottom of the Discovery Act's questionnaire
 * page. */
export function AutosavedIndicator() {
  const { t } = useLanguage();
  return (
    <p className="mt-6 flex items-center gap-1.5 text-forge-1 text-forge-text-tertiary">
      <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-forge-confirmed" />
      {t("Autosaved locally")}
    </p>
  );
}
