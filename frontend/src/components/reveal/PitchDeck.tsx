import { GlassCard, type GlassCardGlow } from "../../primitives/GlassCard";
import type { Student3PitchSlide } from "../../types/api";
import { ShowMoreButton, useShowMore } from "./ShowMore";

const SLIDE_ACCENT: GlassCardGlow[] = ["accent-2", "emerald", "accent-3"];

const EVIDENCE_LABEL: Record<Student3PitchSlide["evidence_status"], string> = {
  "verified evidence": "Verified evidence",
  "model inference": "Model inference",
  "deterministic assessment": "Calculated from your inputs",
  assumption: "Assumption",
  "evidence required": "Needs evidence",
  unknown: "Unclear",
};

/** Shows the first four slides; the rest open in place. */
const MAX_PITCH_SLIDES = 8;

export function PitchDeck({ slides: rawSlides }: { slides: Student3PitchSlide[] }) {
  const slides = rawSlides.slice(0, MAX_PITCH_SLIDES);
  const { visible, expanded, setExpanded, hiddenCount } = useShowMore(slides, 4);
  if (slides.length === 0) return null;

  return (
    <section id="section-pitch-deck" className="mx-auto w-full max-w-[1100px] scroll-mt-16 px-6 py-8 forge-sm:px-10">
      <p className="forge-eyebrow text-forge-accent-2">
        Build Your Pitch
        <span className="forge-section-accent text-forge-accent-2" aria-hidden="true" />
      </p>
      <h2 className="forge-title-gold mt-3 max-w-[28ch] text-balance font-forge-sans text-forge-5 font-bold leading-[1.25]">
        A pitch deck, drawn from this same analysis
      </h2>
      <p className="forge-body mt-2 max-w-[65ch] text-forge-2">
        Every slide below uses the exact same evidence and numbers as the rest of this analysis —
        nothing here was generated separately.
      </p>

      <div className="mt-6 grid grid-cols-1 gap-4 forge-sm:grid-cols-2">
        {visible.map((slide, i) => {
          return (
            <GlassCard key={slide.title} interactive glow={SLIDE_ACCENT[i % SLIDE_ACCENT.length]} topAccent className="p-5">
              <div className="flex items-start justify-between gap-3">
                <p className="forge-card-title font-semibold">
                  <span className="text-forge-helper">{i + 1}.</span> {slide.title}
                </p>
                <span className="shrink-0 rounded-full border border-forge-surface-border px-2 py-0.5 text-[0.65rem] uppercase tracking-wide text-forge-helper">
                  {EVIDENCE_LABEL[slide.evidence_status]}
                </span>
              </div>
              <ul className="forge-body mt-3 space-y-1.5 text-forge-2">
                {slide.content.map((line, j) => (
                  <li key={j} className="flex gap-2">
                    <span aria-hidden="true" className="text-forge-helper">
                      •
                    </span>
                    <span>{line}</span>
                  </li>
                ))}
              </ul>
            </GlassCard>
          );
        })}
      </div>
      {!expanded && (
        <ShowMoreButton hiddenCount={hiddenCount} onClick={() => setExpanded(true)} itemLabel={`more slides — view full deck (${slides.length} slides)`} />
      )}
    </section>
  );
}
