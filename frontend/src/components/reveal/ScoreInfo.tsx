import { useId, useState } from "react";

/** The explanation opens in the page flow, because the card clips anything positioned over it. */
export function ScoreInfoButton({
  factors,
  why,
  improve,
  interpretation,
}: {
  factors: { name: string; value: string }[];
  why?: string;
  improve?: string;
  interpretation?: string;
}) {
  const [open, setOpen] = useState(false);
  const panelId = useId();

  return (
    <div className="inline-block">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        aria-label="How was this score assessed?"
        onClick={() => setOpen((v) => !v)}
        className="relative flex h-6 w-6 min-w-[1.5rem] items-center justify-center rounded-full border border-forge-surface-border text-[0.7rem] font-semibold text-forge-helper transition-colors before:absolute before:-inset-2.5 before:content-[''] hover:border-forge-accent-2/60 hover:text-forge-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-forge-accent-2"
      >
        i
      </button>
      {open && (
        <div
          id={panelId}
          role="note"
          className="relative z-10 mt-3 w-full max-w-sm rounded-forge-md border border-forge-surface-border bg-forge-surface-1 p-4 text-left shadow-lg"
        >
          {interpretation && (
            <p className="forge-body text-forge-2">{interpretation}</p>
          )}
          {factors.length > 0 && (
            <>
              <p className="mt-3 text-forge-1 uppercase tracking-[0.1em] text-forge-helper">How this was assessed</p>
              <ul className="mt-2 space-y-1">
                {factors.map((factor) => (
                  <li key={factor.name} className="flex items-center justify-between gap-3 text-forge-1">
                    <span className="text-forge-helper">{factor.name}</span>
                    <span className="font-medium text-forge-text">{factor.value}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
          {why && (
            <>
              <p className="mt-3 text-forge-1 uppercase tracking-[0.1em] text-forge-helper">Why this score</p>
              <p className="forge-body mt-1 text-forge-2">{why}</p>
            </>
          )}
          {improve && (
            <>
              <p className="mt-3 text-forge-1 uppercase tracking-[0.1em] text-forge-helper">What would improve it</p>
              <p className="forge-body mt-1 text-forge-2">{improve}</p>
            </>
          )}
        </div>
      )}
    </div>
  );
}
