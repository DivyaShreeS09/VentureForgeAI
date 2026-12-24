import { useEffect, useState } from "react";
import { useOptionalAuth } from "../../context/AuthContext";
import { useLanguage } from "../../context/LanguageContext";
import { HOSTED } from "../../services/api";

/** The free online server sleeps when idle. Says so when the first answer takes more than a moment. */
export function WakingNotice() {
  const { t } = useLanguage();
  const auth = useOptionalAuth();
  const waiting = HOSTED && auth?.status === "loading";
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!waiting) return;
    const timer = setTimeout(() => setSlow(true), 3_000);
    return () => {
      clearTimeout(timer);
      setSlow(false);
    };
  }, [waiting]);

  return (
    <div role="status" className="pointer-events-none fixed inset-x-4 bottom-4 z-50 flex justify-center">
      {waiting && slow && (
        <p className="metal-panel rounded-forge-md px-4 py-3 text-forge-1 text-forge-text">
          {t("The free server is waking up. This can take about a minute.")}
        </p>
      )}
    </div>
  );
}
