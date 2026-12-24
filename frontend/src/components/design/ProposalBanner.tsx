import { useLanguage } from "../../context/LanguageContext";
import type { ReactNode } from "react";
import { primaryButton, quietButton } from "../planning/ui";

interface Props {
  instruction: string;
  applied: string[];
  refused: { reason?: string; message?: string }[];
  previewing: boolean;
  dirty: boolean;
  busy: boolean;
  canWrite: boolean;
  onPreview: () => void;
  onApprove: () => void;
  onReject: () => void;
  /** Anything more to know before deciding. */
  children?: ReactNode;
}

/** A suggestion that waits for the person's approval; shared by the studios and the launch plan. */
export function ProposalBanner(p: Props) {
  const { t } = useLanguage();
  return (
    <section aria-label={t("Suggested change")} className="metal-panel flex flex-wrap items-start gap-x-6 gap-y-3 rounded-forge-lg px-5 py-3 text-forge-2">
      <div className="max-h-40 min-w-[16rem] flex-1 space-y-1 overflow-y-auto">
      <p className="font-semibold text-forge-text">{t("A suggestion is waiting for you")}: “{p.instruction}”</p>
      <ul className="text-forge-1 text-forge-text-secondary">{p.applied.map((a, i) => <li key={i}>{a}</li>)}</ul>
      {p.refused.length > 0 && <p className="text-forge-notsure">{t("Left out")}: {p.refused.map((r) => r.message ?? r.reason).join("; ")}</p>}
      {p.children}
      {p.dirty && <p className="text-forge-notsure">{t("Save or undo your own edits before approving.")}</p>}
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={quietButton} aria-pressed={p.previewing} onClick={p.onPreview}>{p.previewing ? t("Show my design") : t("Preview")}</button>
        {p.canWrite && <button type="button" className={primaryButton} disabled={p.busy || p.dirty} onClick={p.onApprove}>{t("Approve and save")}</button>}
        {p.canWrite && <button type="button" className={quietButton} disabled={p.busy} onClick={p.onReject}>{t("Reject")}</button>}
      </div>
    </section>
  );
}
