import { GlassCard, type GlassCardGlow } from "../../primitives/GlassCard";
import type { BusinessPlan } from "../../types/api";

// Each checklist category gets its own semantic accent (validation=cyan, people=violet,
// documents/permissions=gold, tools/resources=blue, marketing=ember) so the five cards read as
// distinct kinds of task at a glance instead of one repeated faded-purple shape. `glow` drives
// both the card's own top-edge accent line and its faint internal wash.
const SECTIONS: { key: keyof BusinessPlan["checklist"]; label: string; tone: string; glow: GlassCardGlow }[] = [
  { key: "validate", label: "Things to validate", tone: "text-forge-cyan", glow: "accent-3" },
  { key: "people_to_contact", label: "People to contact", tone: "text-forge-violet", glow: "accent-2" },
  { key: "documents_permissions", label: "Documents / permissions to check", tone: "text-forge-gold", glow: "accent" },
  { key: "tools_suppliers", label: "Tools / suppliers / resources to find", tone: "text-forge-info", glow: "blue" },
  { key: "marketing_launch", label: "Marketing launch tasks", tone: "text-forge-ember", glow: "ember" },
];

export const hasChecklist = (plan: BusinessPlan) => SECTIONS.some(({ key }) => (plan.checklist?.[key] ?? []).length > 0);

/** Product Architecture Correction — Section: Business Launch Checklist. Deliberately generic,
 * non-jurisdiction-specific phrasing ("check local food registration and municipal requirements")
 * — never a fabricated license name or fee, per the explicit non-negotiable rule. Templated per
 * track (see app.analysis.business_plan._CHECKLIST_BY_TRACK), never invented per venture. */
export function Checklist({ plan }: { plan: BusinessPlan }) {
  // Plans made since business_plan_version v2 carry no template checklist.
  if (!hasChecklist(plan)) return null;
  return (
    <section id="section-checklist" className="mx-auto w-full max-w-[1100px] scroll-mt-16 px-6 py-8 forge-sm:px-10">
      <p className="forge-eyebrow text-forge-violet">Business Launch Checklist</p>
      <h2 className="forge-title-gold mt-3 max-w-[28ch] text-balance font-forge-sans text-forge-5 font-bold leading-[1.25]">
        What to line up before you launch
      </h2>
      <div className="mt-6 grid grid-cols-1 gap-4 forge-sm:grid-cols-2">
        {SECTIONS.map(({ key, label, tone, glow }) => (
          <GlassCard key={key} interactive glow={glow} topAccent className="p-5">
            <p className={`forge-eyebrow ${tone}`}>{label}</p>
            <ul className="mt-3 flex flex-col gap-2">
              {plan.checklist[key].map((item, i) => (
                <li key={i} className="forge-body text-forge-2">
                  · {item}
                </li>
              ))}
            </ul>
          </GlassCard>
        ))}
      </div>
    </section>
  );
}
