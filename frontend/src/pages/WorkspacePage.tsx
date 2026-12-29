import { lazy, Suspense, useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { setCurrentVenture } from "../app/currentVenture";
import { FROM_TAB, PLACES, placeAt, type Space } from "../app/places";
import { EvidencePanel } from "../components/evidence/EvidencePanel";
import { Orb } from "../components/brand/Orb";
import * as api from "../services/api";
import { useLanguage } from "../context/LanguageContext";
import { Blueprint } from "../components/planning/Blueprint";
import { CheckupPanel } from "../components/planning/CheckupPanel";
import { FinancePanel } from "../components/planning/FinancePanel";
import { LocationPanel } from "../components/planning/LocationPanel";
import { ProcurementPanel } from "../components/planning/ProcurementPanel";
import { ResearchPanel } from "../components/planning/ResearchPanel";
import { Loading, Pill, Segmented, WorkspaceTabs, type NavItem } from "../primitives/Workspace";
import type { VentureSummary } from "../types/assistant";

const ExecutionPanel = lazy(() => import("../components/execution/ExecutionPanel").then((m) => ({ default: m.ExecutionPanel })));
const DesignStudio = lazy(() => import("../components/design/DesignStudio").then((m) => ({ default: m.DesignStudio })));

const SPACES: (NavItem & { id: Space | "network" })[] = [
  { id: "overview", label: "Overview", icon: "checkup" },
  { id: "research", label: "Research", icon: "research" },
  { id: "design", label: "Design studio", icon: "design" },
  { id: "finance", label: "Finance", icon: "finance" },
  { id: "network", label: "Network", icon: "network" },
  { id: "launch", label: "Launch plan", icon: "execution" },
];
const PARTS: Partial<Record<Space, { id: string; label: string }[]>> = {
  overview: [{ id: "summary", label: "Summary" }, { id: "blueprint", label: "Blueprint" }],
  research: [{ id: "location", label: "Market & location" }, { id: "publications", label: "Publications" }, { id: "patents", label: "Patents" }, { id: "readiness", label: "Technology readiness" }, { id: "evidence", label: "Evidence" }],
  finance: [{ id: "plan", label: "Plan" }, { id: "procurement", label: "Procurement" }],
};
const ACCESS = { editor: "Can edit", viewer: "View only" } as const;

/** The planning workspaces of one venture. Calculations come from the server; the assistant
 * reads and uses the same saved plans. */
export function WorkspacePage() {
  const { startupId = "" } = useParams();
  const { t } = useLanguage();
  const [venture, setVenture] = useState<VentureSummary | null | undefined>(undefined);
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  // The address says what is open, so the navigation, links and the Back button all agree.
  const [space, part] = FROM_TAB[params.get("tab") ?? ""] ?? FROM_TAB.overview;
  const open = (id: string) => (id === "network" ? navigate("/network") : setParams(`tab=${id}`));

  useEffect(() => {
    void api.listVentures().then(
      (all) => {
        const found = all.find((v) => v.id === startupId) ?? null;
        setVenture(found);
        setCurrentVenture(found);
      },
      () => setVenture(null),
    );
  }, [startupId]);

  if (venture === undefined) return <main className="min-h-[100dvh] px-6 py-14"><Loading /></main>;
  if (!venture) {
    return (
      <main className="mx-auto min-h-[100dvh] max-w-xl px-6 py-14 font-forge-sans">
        <h1 className="font-semibold tracking-tight text-forge-5 text-forge-text">{t("Venture not found")}</h1>
        <Link to="/ventures" className="mt-4 inline-block underline underline-offset-4 text-forge-text">{t("Back to my ventures")}</Link>
      </main>
    );
  }
  const canWrite = venture.access === "owner" || venture.access === "editor";

  // The studios fill the window and scroll inside their own panels; the other workspaces are pages.
  const editor = space === "design";
  const place = PLACES.find((p) => p.id === placeAt(params))?.label ?? "Design studios";

  return (
    <main className={`flex min-h-[100dvh] flex-col pt-14 font-forge-sans print:!p-0 lg:pt-0 ${editor ? "lg:h-[100dvh]" : "pb-16"}`}>
      <header className="metal-bar print:hidden sticky top-14 z-30 flex flex-wrap items-center gap-x-5 border-b border-forge-surface-border px-4 lg:top-0 lg:min-h-[64px] lg:flex-nowrap lg:px-6">
        <div className="flex min-w-0 flex-1 items-center gap-2 py-1.5 lg:flex-initial">
          <Link to="/ventures" aria-label={t("My ventures")} title={t("My ventures")} className="-ml-2 grid h-11 w-9 shrink-0 place-items-center rounded-forge-md text-forge-4 text-forge-text-tertiary hover:text-forge-text">
            <span aria-hidden="true">‹</span>
          </Link>
          <h1 title={venture.name} className="truncate text-forge-4 font-bold tracking-tight first-letter:uppercase">{venture.name}</h1>
          <span className="hidden shrink-0 items-center gap-2 text-forge-3 text-forge-text-secondary lg:flex"><span aria-hidden="true" className="text-forge-gold">/</span>{t(place)}</span>
          {venture.access !== "owner" && <Pill tone={canWrite ? "good" : "neutral"}>{t(ACCESS[venture.access])}</Pill>}
        </div>
        {/* On a wide screen the sidebar lists the same places. */}
        <div className="order-last w-full min-w-0 lg:hidden"><WorkspaceTabs label={t("Workspaces")} items={SPACES.map((x) => ({ ...x, label: t(x.label) }))} value={space} onChange={open} /></div>
        <Link className="metal-silver my-1.5 ml-auto flex min-h-[44px] shrink-0 items-center gap-2 rounded-full pl-2 pr-4 text-forge-1 font-semibold" to={`/ventures/${venture.id}/assistant`}>
          <Orb className="h-8 w-8" />{t("Assistant")}
        </Link>
      </header>
      <section key={space} className={`panel-in flex min-w-0 flex-1 flex-col gap-4 px-4 print:!p-0 lg:px-6 ${editor ? "min-h-0 py-2" : "py-5"}`}>
        {PARTS[space] && (
          <div className={space === "research" && part !== "location" ? "print:hidden" : "lg:hidden print:hidden"}>
            <Segmented
              label={t("Section")}
              options={PARTS[space]!.map((x) => ({ ...x, label: t(x.label) }))}
              value={part}
              onChange={(id) => open(id === "summary" ? "overview" : id === "plan" ? "finance" : id)}
            />
          </div>
        )}
        <div role="tabpanel" id={`panel-${space}`} aria-labelledby={`tab-${space}`} className={editor ? "flex min-h-0 flex-1 flex-col" : ""}>
          {space === "overview" && part === "summary" && <CheckupPanel startupId={startupId} onOpen={open} />}
          {space === "overview" && part === "blueprint" && <Blueprint startupId={startupId} canWrite={canWrite} onOpen={open} />}
          {space === "finance" && part === "plan" && <FinancePanel startupId={startupId} canWrite={canWrite} />}
          {space === "finance" && part === "procurement" && <ProcurementPanel startupId={startupId} canWrite={canWrite} />}
          {space === "research" && part === "location" && <LocationPanel startupId={startupId} canWrite={canWrite} />}
          {space === "research" && ["publications", "patents", "readiness"].includes(part) && <ResearchPanel tool={part as "publications" | "patents" | "readiness"} startupId={startupId} canWrite={canWrite} isOwner={venture.access === "owner"} />}
          {space === "research" && part === "evidence" && <EvidencePanel startupId={startupId} canWrite={canWrite} isOwner={venture.access === "owner"} />}
          {space === "design" && (
            <Suspense fallback={<Loading />}>
              <DesignStudio startupId={startupId} canWrite={canWrite} />
            </Suspense>
          )}
          {space === "launch" && (
            <Suspense fallback={<Loading />}>
              <ExecutionPanel startupId={startupId} canWrite={canWrite} />
            </Suspense>
          )}
        </div>
      </section>
    </main>
  );
}
