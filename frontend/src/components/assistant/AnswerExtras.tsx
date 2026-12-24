import { Link } from "react-router-dom";
import { useLanguage } from "../../context/LanguageContext";
import type { ToolRecord } from "../../types/assistant";
import type { LocationArea } from "../../types/planning";

const metres = (m: number) => (m >= 1000 ? `${Math.round(m / 100) / 10} km` : `${m} m`);

/** The businesses a location question found, nearest first. */
function PlacesFound({ areas }: { areas: LocationArea[] }) {
  const { t } = useLanguage();
  return (
    <>
      {areas.map((area) => {
        const inside = area.competitors.length > 0;
        const rows = (inside ? area.competitors : area.beyond ?? []).slice(0, 6);
        if (rows.length === 0) return null;
        const total = area.profile.roles.competitors?.count ?? rows.length;
        return (
          <section key={area.label} className="mt-4 overflow-hidden rounded-forge-md border border-forge-text/12">
            <h3 className="border-b border-forge-text/10 bg-forge-text/[.04] px-4 py-2.5 text-forge-2 font-semibold text-forge-text">
              {inside
                ? `${total} ${t("listed within")} ${metres(area.profile.radius_m)} ${t("of")} ${area.label}`
                : `${t("Nearest to")} ${area.label}, ${t("outside")} ${metres(area.profile.radius_m)}`}
            </h3>
            <ol>
              {rows.map((p) => (
                <li key={p.id} className="flex items-baseline justify-between gap-4 border-b border-forge-text/[.07] px-4 py-2.5 last:border-0">
                  <span className="min-w-0">
                    <a href={p.osm_url} target="_blank" rel="noreferrer" className="font-medium text-forge-text underline-offset-4 hover:underline">{p.name}</a>
                    <span className="block text-forge-1 text-forge-text-secondary">
                      {[p.categories.join(", "), p.address, p.source].filter(Boolean).join(" · ")}
                    </span>
                  </span>
                  <span className="shrink-0 text-forge-2 font-medium tabular-nums text-forge-accent">{metres(p.distance_m)}</span>
                </li>
              ))}
            </ol>
          </section>
        );
      })}
    </>
  );
}

/** Where the work a tool did can be seen and changed. */
const OPEN_IN: Record<string, [string, string]> = {
  area_evidence: ["location", "Open on the map"],
  design_layout: ["design", "Open in the design studio"],
  design_product: ["design", "Open in the design studio"],
  design_software: ["design", "Open in the design studio"],
  edit_design: ["design", "Review in the design studio"],
  saved_design: ["design", "Open in the design studio"],
  plan_finances: ["finance", "Open the finance plan"],
  money_statement: ["finance", "Open the finance plan"],
  edit_execution: ["launch", "Review in the launch plan"],
  execution_overview: ["launch", "Open the launch plan"],
  draft_strategy: ["launch", "Review in the launch plan"],
};

/** What belongs beside an answer: found places as a list, and one way on to the workspace. */
export function AnswerExtras({ tools, startupId }: { tools: ToolRecord[]; startupId?: string }) {
  const { t } = useLanguage();
  const done = tools.filter((r) => r.status === "ok");
  const places = done.filter((r) => r.name === "area_evidence" && Array.isArray(r.data?.areas));
  const links = [...new Map(done.filter((r) => OPEN_IN[r.name]).map((r) => [OPEN_IN[r.name][0], OPEN_IN[r.name]])).values()];
  return (
    <>
      {places.map((r) => <PlacesFound key={r.call_id} areas={r.data!.areas as LocationArea[]} />)}
      {startupId && links.length > 0 && (
        <p className="mt-3 flex flex-wrap gap-2">
          {links.map(([to, label]) => (
            <Link key={to} to={`/ventures/${startupId}/plan?tab=${to}`} className="metal-silver inline-flex min-h-[40px] items-center rounded-full px-4 text-forge-2 font-medium">{t(label)}</Link>
          ))}
        </p>
      )}
    </>
  );
}
