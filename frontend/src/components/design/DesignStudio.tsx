import { lazy, Suspense, useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import type { Studio as Kind } from "../../app/places";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import { Loading, Segmented } from "../../primitives/Workspace";
import { DesignPanel } from "./DesignPanel";

const ProductStudio = lazy(() => import("./ProductStudio").then((m) => ({ default: m.ProductStudio })));
const SoftwareStudio = lazy(() => import("./SoftwareStudio").then((m) => ({ default: m.SoftwareStudio })));

/** The kind of design this venture already has, so its own work opens first. */
async function savedKind(startupId: string): Promise<Kind> {
  const has = (r: PromiseSettledResult<{ document?: unknown; proposal?: unknown }>) => r.status === "fulfilled" && Boolean(r.value.document ?? r.value.proposal);
  const [space, software, product] = await Promise.allSettled([api.getDesign(startupId), api.getSoftwareDesign(startupId), api.getProductDesign(startupId)]);
  if (has(space)) return "space";
  if (has(software)) return "software";
  if (has(product)) return "product";
  // Nothing drawn yet: open the studio that fits the venture.
  const guide = await api.getGuide(startupId).catch(() => null);
  const kinds = ["space", "product", "software"] as const;
  return kinds.find((k) => guide?.next_steps.some((s) => s.to.endsWith(`studio=${k}`))) ?? kinds.find((k) => guide?.workspaces.includes(k)) ?? "space";
}

/** The design studio of a venture: a physical space, a software product or a physical product. */
export function DesignStudio({ startupId, canWrite }: { startupId: string; canWrite: boolean }) {
  const { t } = useLanguage();
  const [params, setParams] = useSearchParams();
  const kind = params.get("studio") as Kind | null;
  const setKind = (studio: Kind, replace = false) => setParams({ tab: "design", studio }, { replace });
  useEffect(() => {
    if (kind) return;
    let current = true;
    void savedKind(startupId).then((k) => current && setKind(k, true));
    return () => { current = false; };
  }, [startupId, kind]); // eslint-disable-line react-hooks/exhaustive-deps
  // The sidebar offers the three studios on a wide screen.
  const switcher = (
    <div className="lg:hidden">
      <Segmented
        label={t("What are you designing?")}
        options={[["space", "A physical space"], ["software", "A software product"], ["product", "A physical product"]].map(([id, label]) => ({ id, label: t(label) }))}
        value={kind ?? ""}
        onChange={(k) => setKind(k as Kind)}
      />
    </div>
  );
  if (kind === null) return <Loading />;
  if (kind === "space") return <DesignPanel startupId={startupId} canWrite={canWrite} switcher={switcher} />;
  const Studio = kind === "software" ? SoftwareStudio : ProductStudio;
  return (
    <Suspense fallback={<Loading />}>
      <Studio startupId={startupId} canWrite={canWrite} switcher={switcher} />
    </Suspense>
  );
}
