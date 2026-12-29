import { useState } from "react";
import { useLanguage } from "../../context/LanguageContext";
import type { BlueprintDocument, DeckSlide } from "../../types/planning";
import { BasisTag } from "./BasisTag";
import { DesignPicture, EvidenceSoFar, MoneyMade, MoneyNeeded, NextMilestones, Progress, Still, useDeckRecords } from "./DeckVisuals";
import { primaryButton, quietButton } from "./ui";

const SLIDE = "deck-slide relative flex aspect-[16/9] min-h-[18rem] w-full flex-col overflow-hidden rounded-forge-lg metal-panel p-5 sm:p-10";

/** Slides whose picture fills the height given to it. */
const WIDE = new Set(["The solution"]);

/** A slide's words: the first line leads, the rest support it. */
function Lines({ lines, alone }: { lines: DeckSlide["lines"]; alone: boolean }) {
  const { t } = useLanguage();
  return (
    <ul className={`space-y-4 overflow-auto ${alone ? "max-w-5xl self-center" : ""}`}>
      {lines.map((line, j) => (
        <li key={j} className={j ? "border-l-2 border-forge-accent/50 pl-4" : ""}>
          <p className={`text-forge-text first-letter:uppercase ${j ? (alone ? "text-forge-4" : "text-forge-2") : `${alone ? "text-forge-6" : "text-forge-4"} text-balance font-semibold leading-snug`}`}>{t(line.text)}</p>
          <p className="text-forge-1 text-forge-text-secondary">{line.detail && `${t(line.detail)} `}<BasisTag basis={line.basis} /></p>
        </li>
      ))}
    </ul>
  );
}

/** Each risk beside what is planned for it. */
function RiskCards({ lines }: { lines: DeckSlide["lines"] }) {
  const { t } = useLanguage();
  return (
    <ul className="grid content-center gap-5 sm:grid-cols-2 print:grid-cols-2">
      {lines.map((x) => (
        <li key={x.text} className="rounded-forge-md border-l-4 border-forge-risk bg-forge-text/[.04] p-6">
          <p className="text-forge-4 font-semibold text-forge-text">{x.text}</p>
          <p className="mt-2 text-forge-1 font-semibold text-forge-confirmed">{t("What we do about it")}</p>
          <p className="text-forge-3 text-forge-text">{t(x.detail)}</p>
        </li>
      ))}
    </ul>
  );
}

/** The pitch as slides, one at a time on screen and one to a page in the PDF. Every line is
 * a statement from the Blueprint, with where it comes from. */
export function PitchDeck({ startupId, doc, introduction, onBack, onWrite }: { startupId: string; doc: BlueprintDocument; introduction: string; onBack: () => void; onWrite: () => void }) {
  const { t } = useLanguage();
  const [at, setAt] = useState(0);
  const records = useDeckRecords(startupId);
  const [still, setStill] = useState("");
  // The room has a floor plan of its own, so its 3D picture is for the first page only.
  const said = (title: string) => (doc.deck ?? []).find((s) => s.title === title && s.lines.length);
  const roomStill = records.scene && still;
  const who = said("Who it is for");
  // Beside the problem when it is written, else under the solution: alone they fill no slide.
  const host = ["The problem", "The solution"].find(said);
  const whoCard = who && host && <div className="self-center rounded-forge-lg bg-forge-text/[.04] p-6"><p className="mb-3 text-forge-2 font-semibold text-forge-accent">{t("Who it is for")}</p><Lines lines={who.lines.slice(0, 3)} alone={false} /></div>;
  const around = (doc.sections ?? []).flatMap((s) => s.blocks).find((b) => b.title === "Around your location" && b.statements.length)?.statements;
  const visual = (title: string) => {
    if (title === "The solution") return (records.scene || records.software || records.product) && <DesignPicture records={records} still={still} />;
    if (title === "How it makes money") return records.finance?.steady_month && <MoneyMade finance={records.finance} planned={records.planned} />;
    if (title === "What it costs") return doc.figures && <MoneyNeeded figures={doc.figures} finance={records.finance} />;
    if (title === "What the evidence shows") return doc.position && <EvidenceSoFar position={doc.position}><Progress doc={doc} /></EvidenceSoFar>;
    if (title === "The problem") return whoCard;
    if (title === "Why choose it") return around && <div className="self-center rounded-forge-lg bg-forge-text/[.04] p-6"><p className="mb-3 text-forge-2 font-semibold text-forge-accent">{t("Around your location")}</p><Lines lines={around.slice(0, 2)} alone={false} /></div>;
    if (title === "What happens next") return doc.milestones.length > 0 && <NextMilestones doc={doc} />;
    return null;
  };
  // The customer sits beside their problem, and progress beside the evidence, when both have words.
  const slides: DeckSlide[] = (doc.deck ?? []).filter((s) => s.lines.length && !(s === who && host) && !(s.title === "Progress so far" && doc.position));
  const missing = (doc.deck ?? []).filter((s) => !s.lines.length);
  const total = slides.length + 1;
  const pictured = Boolean(records.scene || records.software || records.product);
  const shown = (i: number) => (i === at ? "" : "hidden print:flex");
  return (
    <section aria-label={t("Pitch deck")} className="space-y-4">
      {/* Set here, not in the stylesheet: only the deck prints in landscape, and switching page
          types mid-document leaves blank pages. */}
      {(records.scene || records.product) && <Still scene={records.scene} product={records.product} onImage={setStill} />}
      <style>{"@media print { @page { size: 320mm 180mm; margin: 0; } html, body { background: var(--forge-canvas, #fff) !important; } }"}</style>
      <div className="flex flex-wrap items-center gap-2 print:hidden">
        <button type="button" className={quietButton} onClick={onBack}>{t("Back to the Blueprint")}</button>
        <button type="button" className={primaryButton} onClick={() => window.print()}>{t("Print or save as PDF")}</button>
        <span className="ml-auto text-forge-1 text-forge-text-secondary" aria-live="polite">{at + 1} / {total}</span>
        <button type="button" className={quietButton} disabled={at === 0} onClick={() => setAt(at - 1)}>{t("Previous")}</button>
        <button type="button" className={quietButton} disabled={at === total - 1} onClick={() => setAt(at + 1)}>{t("Next")}</button>
      </div>
      <div className={`${SLIDE} ${shown(0)}`}>
        <div className={`grid min-h-0 flex-1 items-center gap-8 ${pictured ? "sm:grid-cols-2 print:grid-cols-2" : ""}`}>
          <div>
            <p className="text-forge-1 font-semibold text-forge-accent">{doc.kind}</p>
            <h2 className="mt-2 text-balance text-forge-7 font-bold leading-tight text-forge-text">{doc.name}</h2>
            <p className="mt-3 max-w-3xl text-forge-3 text-forge-text-secondary">{introduction || doc.description}</p>
          </div>
          {pictured && <div className="h-full min-h-0">{roomStill ? <img src={still} alt={t("3D view of the design")} className="h-full w-full rounded-forge-md object-contain" /> : <DesignPicture records={records} still={still} />}</div>}
        </div>
      </div>
      {slides.map((slide, i) => {
        const picture = visual(slide.title);
        // The cost chart carries its figures, so only the founder's own words stay beside it.
        const lines = slide.title === "What it costs" && picture ? (slide.written ? slide.lines.slice(0, 1) : []) : slide.title === "How it makes money" && picture ? slide.lines.slice(0, 2) : slide.lines.slice(0, 4);
        const risks = slide.title === "Risks and what we do about them";
        return (
          <div key={slide.title} className={`${SLIDE} ${shown(i + 1)}`}>
            <h3 className="flex items-baseline gap-3 text-forge-5 font-bold text-forge-accent">{t(slide.title)}<span className="ml-auto text-forge-1 font-normal text-forge-text-tertiary">{doc.name} · {i + 2}</span></h3>
            <div className={`mt-5 grid min-h-0 flex-1 gap-8 ${WIDE.has(slide.title) ? "" : "items-center"} ${picture && lines.length ? "sm:grid-cols-2 print:grid-cols-2" : ""}`}>
              {risks ? <RiskCards lines={lines} /> : lines.length > 0 && (slide.title === "The solution" && host === slide.title && whoCard ? <div className="flex flex-col justify-center gap-6"><Lines lines={lines} alone={false} /><div>{whoCard}</div></div> : <Lines lines={lines} alone={!picture} />)}
              {picture}
            </div>
          </div>
        );
      })}
      {missing.length > 0 && (
        <p className="text-forge-1 text-forge-text-secondary print:hidden">
          {t("Not in the deck yet")}: {missing.map((s) => t(s.title)).join(", ")}.{" "}
          <button type="button" className="underline decoration-forge-accent underline-offset-4" onClick={onWrite}>{t("Write them in the Launch plan")}</button>
        </p>
      )}
    </section>
  );
}
