import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { SuppliersTab } from "../components/network/SuppliersTab";
import * as api from "../services/api";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { DiscoverTab } from "../components/network/DiscoverTab";
import { ListingsTab } from "../components/network/ListingsTab";
import { ProfileTab } from "../components/network/ProfileTab";
import { RequestsTab } from "../components/network/RequestsTab";
import { PUBLISH } from "../components/network/shared";
import { quietButton } from "../components/planning/ui";
import { EmptyState, PageHeader, Segmented, useChosenTabInView } from "../primitives/Workspace";
import type { VentureSummary } from "../types/assistant";

type Tab = "discover" | "requests" | "listings" | "suppliers" | "profile" | "moderation";
const INTRO: Record<string, string> = {
  founder: "Find collaborators, researchers, mentors and suppliers, ask for quotations, and publish a summary of your venture for investors.",
  collaborator: "Find ventures and researchers to work with, keep your skills and availability up to date, and answer invitations.",
  researcher: "Share your research interests and publication references, list opportunities, and find founders and collaborators.",
  mentor: "Keep your expertise and availability current, answer mentorship requests, and give structured feedback on the ventures founders share with you.",
  investor: "See the venture summaries founders chose to publish and tell them you are interested. Nothing here moves money or agrees to terms.",
  supplier: "List what you supply, answer quotation requests, and keep your availability current. Prices you enter are shown as yours, not verified.",
};

/** The Network: people, listings and requests, shaped by the account's role. Everything shown
 * was typed in by someone; nothing is verified by VentureForge. */
export function NetworkPage() {
  const { user } = useAuth();
  const { t } = useLanguage();
  const roles = user?.roles ?? [];
  const [role, setRole] = useState<string>(user?.primary_role ?? "founder");
  const [params] = useSearchParams();
  const [tab, setTab] = useState<Tab>((params.get("tab") as Tab | null) ?? "discover");
  const tabRow = useChosenTabInView(tab);
  const [ventures, setVentures] = useState<VentureSummary[]>([]);
  const [moderator, setModerator] = useState(false);
  useEffect(() => {
    void api.listVentures().then(setVentures, () => undefined);
    void api.getProfile().then((p) => setModerator(Boolean(p.moderator)), () => undefined);
  }, []);
  const tabs: [Tab, string][] = [["discover", "Discover"], ["requests", "Requests"], ["profile", "My profile"]];
  if (role === "founder") tabs.splice(2, 0, ["suppliers", "Saved suppliers"]);
  if (PUBLISH[role]) tabs.splice(2, 0, ["listings", "My listings"]);
  if (moderator) tabs.push(["moderation", "Moderation"]);
  return (
    <main className="mx-auto min-h-[100dvh] max-w-[100rem] px-4 pb-24 pt-20 md:pt-8 font-forge-sans sm:px-6">
      <PageHeader
        eyebrow={`${t("Network")} · ${t(role)}`}
        title={t("People and opportunities")}
        actions={roles.length > 1 && <Segmented label={t("Working as")} options={roles.map((r) => ({ id: r, label: t(r) }))} value={role} onChange={setRole} />}
      >
        <p className="mt-2 max-w-3xl text-forge-2 text-forge-text-secondary">{t(INTRO[role] ?? INTRO.founder)}</p>
      </PageHeader>
      <div className="grid gap-6 lg:grid-cols-[13rem_minmax(0,1fr)]">
        <div ref={tabRow} role="tablist" aria-orientation="vertical" aria-label={t("Network sections")} className="flex gap-1 overflow-x-auto lg:flex-col lg:self-start lg:overflow-visible metal-panel rounded-forge-lg p-1.5">
          {tabs.map(([id, label]) => (
            <button key={id} type="button" role="tab" aria-selected={tab === id} className={`min-h-[44px] shrink-0 rounded-forge-md px-4 text-left text-forge-2 transition-colors ${tab === id ? "metal-gold font-semibold" : "text-forge-text-secondary hover:bg-forge-text/[.05] hover:text-forge-text"}`} onClick={() => setTab(id)}>{t(label)}</button>
          ))}
        </div>
        <div className="min-w-0">
          {tab === "discover" && <DiscoverTab role={role} ventures={ventures} kind={params.get("kind") ?? ""} onOpen={setTab} />}
          {tab === "requests" && <RequestsTab role={role} ventures={ventures} openId={params.get("open")} />}
          {tab === "suppliers" && <SuppliersTab />}
          {tab === "listings" && <ListingsTab role={role} ventures={ventures} />}
          {tab === "profile" && <ProfileTab role={role} />}
          {tab === "moderation" && <Moderation />}
        </div>
      </div>
    </main>
  );
}

function Moderation() {
  const { t } = useLanguage();
  const [rows, setRows] = useState<{ id: string; target_type: string; target_id: string; reason: string }[]>([]);
  const load = () => void api.openReports().then(setRows, () => undefined);
  useEffect(load, []);
  const act = (id: string, action: "dismiss" | "remove") => void api.resolveReport(id, action).then(load);
  if (!rows.length) return <EmptyState icon="checkup">{t("No open reports.")}</EmptyState>;
  return (
    <ul className="space-y-2">
      {rows.map((r) => (
        <li key={r.id} className="rounded-forge-md border border-forge-text/[.12] p-3 text-forge-2">
          <p>{r.target_type} {r.target_id}: {r.reason}</p>
          <div className="mt-1 flex gap-2"><button type="button" className={quietButton} onClick={() => act(r.id, "dismiss")}>{t("Dismiss")}</button>{r.target_type === "listing" && <button type="button" className={quietButton} onClick={() => act(r.id, "remove")}>{t("Remove listing")}</button>}</div>
        </li>
      ))}
    </ul>
  );
}
