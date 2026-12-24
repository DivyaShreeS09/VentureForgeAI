import type { Analysis, MentorInterpretation, VenturePositioning } from "../../../types/api";
import { PositioningCorrection } from "../PositioningCorrection";
import { Scene } from "../Scene";
import { highlightKeywords } from "../../../utils/highlightKeywords";

/** Scene 2 — What We Understood. Reflects the idea back better than the founder described it;
 * assumptions are labeled honestly (low-confidence positioning, secondary domains) rather than
 * presented as settled fact. */
export function UnderstandingScene({
  analysisId,
  mentor,
  positioning,
  onCorrected,
}: {
  analysisId: string;
  mentor: MentorInterpretation;
  positioning: VenturePositioning | null;
  onCorrected: (updated: Analysis) => void;
}) {
  const { summary, target_user, problem, proposed_solution, business_context } = mentor.idea_understanding;

  return (
    <Scene eyebrow="What We Understood">
      <p className="max-w-[58ch] text-balance font-forge-sans text-forge-5 leading-[1.35] text-forge-warm forge-sm:text-forge-6">
        {highlightKeywords(summary)}
      </p>

      <div className="mt-10 grid grid-cols-1 gap-6 forge-sm:grid-cols-2">
        <div>
          <p className="text-forge-1 uppercase tracking-[0.1em] text-forge-helper">Who it's for</p>
          <p className="forge-body mt-1.5 text-forge-2">{target_user}</p>
        </div>
        <div>
          <p className="text-forge-1 uppercase tracking-[0.1em] text-forge-helper">The problem</p>
          <p className="forge-body mt-1.5 text-forge-2">{problem}</p>
        </div>
        <div>
          <p className="text-forge-1 uppercase tracking-[0.1em] text-forge-helper">What you're building</p>
          <p className="forge-body mt-1.5 text-forge-2">{proposed_solution}</p>
        </div>
        <div>
          <p className="text-forge-1 uppercase tracking-[0.1em] text-forge-helper">Business context</p>
          <p className="forge-body mt-1.5 text-forge-2">{business_context}</p>
        </div>
      </div>

      {positioning && (
        <div className="mt-10 border-t border-forge-text/[.08] pt-6">
          <p className="forge-body text-forge-2">
            I'm reading this as <span className="text-forge-warm">{positioning.primary_domain}</span>
            {positioning.is_low_confidence && <span className="text-forge-notsure"> — though I'm not fully sure yet</span>}.
          </p>
          {positioning.secondary_domains.length > 0 && (
            <p className="forge-muted mt-1 text-forge-1">
              Could also touch: {positioning.secondary_domains.join(", ")}
            </p>
          )}
          <PositioningCorrection
            analysisId={analysisId}
            currentPrimaryDomain={positioning.primary_domain}
            onCorrected={onCorrected}
          />
        </div>
      )}
    </Scene>
  );
}
