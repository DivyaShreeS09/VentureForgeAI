import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useLanguage } from "../../context/LanguageContext";
import { Icon } from "../../primitives/Icon";
import { getCheckup } from "../../services/api";
import type { VentureGuide } from "../../types/api";

/** Where to go next: what the saved records call for, as Overview says it, then the founder's
 * own priorities. */
export function NextSteps({ startupId, guide, narrow }: { startupId: string; guide: VentureGuide | null; narrow?: boolean }) {
  const { t } = useLanguage();
  const [now, setNow] = useState<VentureGuide["next_steps"][number] | null>(null);
  useEffect(() => {
    let current = true;
    setNow(null);
    if (!narrow) getCheckup(startupId).then(({ position }) => current && position && setNow({ title: position.next.title, why: position.next.why, to: `/ventures/${startupId}/plan?tab=${position.next.tab}` }), () => undefined);
    return () => { current = false; };
  }, [startupId, narrow]);
  // Leave out a step that opens the page it is shown on.
  const listed = guide?.next_steps.filter((s) => !narrow || !s.to.endsWith("tab=overview")) ?? [];
  const steps = now ? [now, ...listed].slice(0, 4) : listed;
  if (!guide || !steps.length) return null;
  return (
    <section aria-label={t("Suggested for you")}>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 className="text-forge-3 font-semibold text-forge-text">{t("Suggested for you")}</h2>
        <Link to={`/ventures/${startupId}/answers`} className="inline-flex min-h-[44px] items-center text-forge-1 font-medium text-forge-accent underline-offset-4 hover:underline">
          {t(guide.discovery ? "Change my answers" : "Answer seven questions to tailor this")}
        </Link>
      </div>
      <ul className={`grid gap-3 sm:grid-cols-2 ${narrow ? "" : "xl:grid-cols-4"}`}>
        {steps.map((s) => (
          <li key={s.title}>
            <Link to={s.to} className="metal-panel hover-lift flex h-full min-h-[88px] items-center gap-3 rounded-forge-lg p-4">
              <span className="min-w-0 flex-1">
                <span className="block text-forge-2 font-semibold text-forge-text">{t(s.title)}</span>
                <span className="mt-0.5 block text-forge-1 text-forge-text-secondary">{t(s.why)}</span>
              </span>
              <Icon name="arrow" className="h-5 w-5 text-forge-accent" />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
