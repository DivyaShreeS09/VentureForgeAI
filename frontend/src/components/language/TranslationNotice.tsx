import { useOptionalAuth } from "../../context/AuthContext";
import { useLanguage } from "../../context/LanguageContext";

/** Says plainly why analysis text stays in English when another language is selected. Interface
 * text is translated by the app itself; nothing is sent to a translation service. */
export function TranslationNotice() {
  const { language, t } = useLanguage();
  const signedIn = useOptionalAuth()?.status === "authenticated";

  if (!signedIn || language === "en") return null;
  return (
    <p
      role="status"
      className="fixed bottom-4 left-1/2 z-30 w-[min(28rem,calc(100vw-2rem))] -translate-x-1/2 rounded-forge-md border border-forge-text/[.16] bg-forge-surface-1/90 px-4 py-3 text-forge-1 text-forge-text-secondary backdrop-blur-md"
    >
      {t("Analysis text cannot be translated yet, so it is shown in English. Interface text is translated.")}
    </p>
  );
}
