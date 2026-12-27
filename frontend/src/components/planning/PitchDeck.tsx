import { useState } from "react";
import { useLanguage } from "../../context/LanguageContext";
import type { BlueprintDocument, DeckSlide } from "../../types/planning";
import { BasisTag } from "./BasisTag";
import { inr, primaryButton, quietButton } from "./ui";

const SLIDE = "deck-slide flex aspect-[16/9] min-h-[18rem] w-full flex-col overflow-hidden rounded-forge-lg metal-panel p-5 sm:p-10";

/** The pitch as slides, one at a time on screen and one to a page in the PDF. Every line is
 * a statement from the Blueprint, with where it comes from. */
export function PitchDeck({ doc, introduction, onBack, onWrite }: { doc: BlueprintDocument; introduction: string; onBack: () => void; onWrite: () => void }) {
  const { t } = useLanguage();
  const [at, setAt] = useState(0);
  const slides: DeckSlide[] = (doc.deck ?? []).filter((s) => s.lines.length);
  const missing = (doc.deck ?? []).filter((s) => !s.lines.length);
  const total = slides.length + 1;
  const shown = (i: number) => (i === at ? "" : "hidden print:flex");
  return (
    <section aria-label={t("Pitch deck")} className="space-y-4">
      {/* Set here, not in the stylesheet: only the deck prints in landscape, and switching page
          types mid-document leaves blank pages. */}
      <style>{"@media print { @page { size: A4 landscape; margin: 8mm; } }"}</style>
      <div className="flex flex-wrap items-center gap-2 print:hidden">
        <button type="button" className={quietButton} onClick={onBack}>{t("Back to the Blueprint")}</button>
        <button type="button" className={primaryButton} onClick={() => window.print()}>{t("Print or save as PDF")}</button>
        <span className="ml-auto text-forge-1 text-forge-text-secondary" aria-live="polite">{at + 1} / {total}</span>
        <button type="button" className={quietButton} disabled={at === 0} onClick={() => setAt(at - 1)}>{t("Previous")}</button>
        <button type="button" className={quietButton} disabled={at === total - 1} onClick={() => setAt(at + 1)}>{t("Next")}</button>
      </div>
      <div className={`${SLIDE} justify-center ${shown(0)}`}>
        <p className="text-forge-1 font-semibold text-forge-accent">{doc.kind}</p>
        <h2 className="mt-2 text-forge-7 font-bold leading-tight text-forge-text">{doc.name}</h2>
        <p className="mt-3 max-w-3xl text-forge-3 text-forge-text-secondary">{introduction || doc.description}</p>
      </div>
      {slides.map((slide, i) => (
        <div key={slide.title} className={`${SLIDE} ${shown(i + 1)}`}>
          <h3 className="text-forge-6 font-bold text-forge-text">{t(slide.title)}</h3>
          {slide.title === "What we are asking for" && doc.figures && (
            <p className="mt-3 text-forge-6 font-bold text-forge-accent">
              {doc.figures.surplus_or_shortfall < 0 ? `${inr(-doc.figures.surplus_or_shortfall)} ${t("still to find")}` : `${t("Capital needed")}: ${inr(doc.figures.total)}`}
            </p>
          )}
          <ul className="mt-4 space-y-3 overflow-auto text-forge-3">
            {slide.lines.slice(0, 6).map((line, j) => (
              <li key={j}>
                <p className="text-forge-text first-letter:uppercase">{line.text}</p>
                <p className="text-forge-1 text-forge-text-tertiary"><BasisTag basis={line.basis} /></p>
              </li>
            ))}
          </ul>
        </div>
      ))}
      {missing.length > 0 && (
        <p className="text-forge-1 text-forge-text-secondary print:hidden">
          {t("Not in the deck yet")}: {missing.map((s) => t(s.title)).join(", ")}.{" "}
          <button type="button" className="underline decoration-forge-accent underline-offset-4" onClick={onWrite}>{t("Write them in the Launch plan")}</button>
        </p>
      )}
    </section>
  );
}
