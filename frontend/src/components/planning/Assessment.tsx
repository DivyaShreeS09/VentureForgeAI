import { useState } from "react";
import { Link } from "react-router-dom";
import { useLanguage } from "../../context/LanguageContext";
import type { Analysis } from "../../types/api";
import { PageHeader, Panel } from "../../primitives/Workspace";
import { BasisTag } from "./BasisTag";
import { PositioningCorrection } from "./PositioningCorrection";
import { primaryButton, quietButton, shortDate } from "./ui";

/** The first reading of an idea: what was understood, why it could work, what to test. It is
 * advice to start from. The Blueprint is where the venture's plan is kept. */
export function Assessment({ analysis, name, onRunAgain }: { analysis: Analysis; name: string | null; onRunAgain: () => void }) {
  const { t } = useLanguage();
  const [corrected, setCorrected] = useState<Analysis | null>(null);
  const shown = corrected ?? analysis;
  const plan = shown.business_plan;
  const venture = `/ventures/${shown.startup_id}`;
  if (shown.status === "FAILED" || !plan) {
    return (
      <main className="mx-auto min-h-[100dvh] max-w-2xl px-6 pb-20 pt-24 font-forge-sans lg:pt-10">
        <h1 className="text-forge-5 font-semibold text-forge-text">{t("This assessment did not finish")}</h1>
        <p role="alert" className="mt-2 text-forge-2 text-forge-text-secondary">{shown.error_message ?? t("Your venture and answers are saved. Run it again, or carry on without it.")}</p>
        <div className="mt-5 flex flex-wrap gap-2">
          <button type="button" className={primaryButton} onClick={onRunAgain}>{t("Run it again")}</button>
          <Link to={`${venture}/plan`} className={quietButton}>{t("Open your venture")}</Link>
        </div>
      </main>
    );
  }
  const understood = shown.mentor_interpretation?.idea_understanding;
  const domain = shown.judge_summary?.venture_positioning?.primary_domain;
  const first = plan.do_this_first[0];
  return (
    <main className="min-h-[100dvh] px-4 pb-20 pt-20 font-forge-sans sm:px-6 lg:pt-8">
      <div className="mx-auto max-w-5xl space-y-4">
        <PageHeader
          eyebrow={`${t("First assessment")} · ${shortDate(shown.created_at.slice(0, 10))}`}
          title={name ?? t("Your venture")}
          actions={<Link to={`${venture}/plan?tab=blueprint`} className={primaryButton}>{t("Continue to the Blueprint")}</Link>}
        />
        <section className="lit-panel rounded-forge-xl metal-panel p-6 sm:p-8">
          <h2 className="text-forge-1 font-semibold text-forge-accent">{t("What I understood")}{plan.business_type_label ? `: ${plan.business_type_label}` : ""}</h2>
          <p className="mt-2 max-w-3xl text-forge-4 font-semibold leading-snug text-forge-text">{plan.short_verdict?.headline ?? understood?.summary}</p>
          {understood && (
            <dl className="mt-5 grid gap-5 text-forge-2 sm:grid-cols-2">
              <div><dt className="text-forge-1 text-forge-text-tertiary">{t("Who it is for")}</dt><dd className="text-forge-text-secondary">{understood.target_user}</dd></div>
              <div><dt className="text-forge-1 text-forge-text-tertiary">{t("The problem")}</dt><dd className="text-forge-text-secondary">{understood.problem}</dd></div>
            </dl>
          )}
          <div className="mt-4 flex flex-wrap items-start gap-x-6 text-forge-1">
            <Link to={`${venture}/answers`} className="inline-flex min-h-[44px] items-center font-medium text-forge-accent underline-offset-4 hover:underline">{t("Not right? Change my answers")}</Link>
            {domain && (
              <details>
                <summary className="min-h-[44px] cursor-pointer py-3 text-forge-text-secondary">{t("Correct the industry")}</summary>
                <PositioningCorrection analysisId={shown.id} currentPrimaryDomain={domain} onCorrected={setCorrected} />
              </details>
            )}
          </div>
        </section>
        {plan.location_scope_note && <p className="text-forge-2 text-forge-text-secondary">{plan.location_scope_note}</p>}
        <div className="grid gap-4 md:grid-cols-2">
          <Panel title={t("Why it could work")} heading="h2" aside={<BasisTag basis="suggestion" />}>
            <ul className="space-y-3 text-forge-2 text-forge-text-secondary">{plan.why_this_could_work.map((x) => <li key={x.advantage}>{x.advantage}</li>)}</ul>
          </Panel>
          <Panel title={t("What to check first")} heading="h2" aside={<BasisTag basis="suggestion" />}>
            <ul className="space-y-3 text-forge-2 text-forge-text-secondary">{plan.what_to_check.map((x) => <li key={x}>{x}</li>)}</ul>
          </Panel>
        </div>
        {first && (
          <Panel title={t("A first test to run")} heading="h2" aside={<BasisTag basis="suggestion" />}>
            <p className="text-forge-3 text-forge-text">{first.action}</p>
            <p className="mt-1 text-forge-2 text-forge-text-secondary">{t("What it tests")}: {first.why}</p>
          </Panel>
        )}
        {plan.risks.length > 0 && (
          <Panel title={t("What could stop it")} heading="h2" aside={<BasisTag basis="suggestion" />}>
            {plan.risks.map((x) => (
              <details key={x.risk} className="border-t border-forge-text/10 text-forge-2 first:border-t-0">
                <summary className="min-h-[44px] cursor-pointer py-2.5 text-forge-text">{x.risk}</summary>
                <p className="pb-3 text-forge-text-secondary">{x.what_you_can_do_now}</p>
              </details>
            ))}
          </Panel>
        )}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
          <p className="max-w-xl text-forge-1 text-forge-text-tertiary">{t("Nothing here has been checked against the real world. The Blueprint keeps these as suggestions until you record evidence.")}</p>
          <button type="button" className={quietButton} onClick={onRunAgain}>{t("Run it again")}</button>
        </div>
      </div>
    </main>
  );
}
