import type { ReactNode } from "react";
import { useLanguage } from "../../context/LanguageContext";
import { Icon, type IconName } from "../../primitives/Icon";

/** Starting points that fill the description box; the person can change the words before asking. */
export function Examples({ items, onPick }: { items: string[]; onPick: (text: string) => void }) {
  const { t } = useLanguage();
  return (
    <div role="group" aria-label={t("Examples to start from")} className="flex flex-wrap gap-2">
      {items.map((item) => (
        <button key={item} type="button" onClick={() => onPick(t(item))} className="metal-silver min-h-[40px] rounded-full px-4 text-left text-forge-1">{t(item)}</button>
      ))}
    </div>
  );
}

/** A studio with nothing saved yet: what it makes, and one place to describe it. */
export function StudioStart({ icon, title, note, children }: { icon: IconName; title: string; note: string; children: ReactNode }) {
  return (
    <section className="hero-panel grid min-h-[60vh] flex-1 grid-cols-1 place-items-center rounded-forge-xl p-6 sm:p-10">
      <div className="w-full min-w-0 max-w-3xl space-y-5">
        <span className="icon-seat grid h-14 w-14 place-items-center rounded-forge-lg"><Icon name={icon} className="h-7 w-7" /></span>
        <h2 className="text-balance break-words text-forge-6 font-bold tracking-tight text-forge-text">{title}</h2>
        <p className="text-forge-2 text-forge-text-secondary">{note}</p>
        {children}
      </div>
    </section>
  );
}
