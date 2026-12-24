import { useState } from "react";
import { Link, NavLink, useLocation, useSearchParams } from "react-router-dom";
import { useCurrentVenture } from "../app/currentVenture";
import { PLACES, placeAt, placeUrl, type Place } from "../app/places";
import { Orb } from "../components/brand/Orb";
import { Wordmark } from "../components/brand/Wordmark";
import { LanguageSelector } from "../components/language/LanguageSelector";
import { AboutModelModal } from "../components/layout/AboutModelModal";
import { ThemeToggle } from "../components/layout/ThemeToggle";
import { useOptionalAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { useCommandCapsule } from "./CommandCapsule";
import { useDockAction } from "./DockActions";
import { Icon, type IconName } from "./Icon";

const ROW = "flex min-h-[38px] w-full items-center gap-3 rounded-forge-md px-3 text-left text-forge-2 transition-colors";
const REST = "text-forge-text-secondary hover:bg-forge-text/[.07] hover:text-forge-text";
const HERE = "metal-gold font-semibold";
/** Hides a caption when the sidebar is slim; every link keeps its name in aria-label or title. */
const CAPTION = "group-data-[slim]/side:hidden";
const BAR_ITEM = "flex shrink-0 min-h-[44px] min-w-[44px] items-center justify-center gap-2 rounded-forge-md px-2 text-forge-1 text-forge-text-secondary hover:bg-forge-text/[.08] hover:text-forge-text";

/** The current venture's workspaces, with the three studios folded under one heading. */
function VentureSection({ id, name }: { id: string; name: string }) {
  const { t } = useLanguage();
  const { pathname } = useLocation();
  const [params] = useSearchParams();
  const at = pathname === `/ventures/${id}/plan` ? placeAt(params) : pathname === `/ventures/${id}/assistant` ? "assistant" : "";
  const inStudio = PLACES.some((p) => p.studio && p.id === at) || at === "design";
  const [chosen, setUnfolded] = useState<boolean | null>(null);
  const unfolded = chosen ?? inStudio;
  const row = (place: Place, inset = false) => (
    <Link key={place.id} title={t(place.label)} aria-label={t(place.label)} to={placeUrl(id, place)} aria-current={at === place.id ? "page" : undefined} className={`${ROW} ${at === place.id ? HERE : REST} ${inset ? "!min-h-[34px] text-forge-1" : ""}`}>
      <Icon name={place.icon} className={inset ? "h-4 w-4" : undefined} />
      <span className={CAPTION}>{t(place.label)}</span>
    </Link>
  );
  const before = PLACES.slice(0, PLACES.findIndex((p) => p.studio));
  const studios = PLACES.filter((p) => p.studio);
  const after = PLACES.slice(before.length + studios.length);
  return (
    <div role="group" aria-label={`${t("Venture")}: ${name}`} className="mt-3 border-t border-forge-surface-border pt-3">
      <p title={name} className="mb-1 truncate px-3 group-data-[slim]/side:hidden text-forge-1 font-semibold text-forge-gold first-letter:uppercase">{name}</p>
      <Link to={`/ventures/${id}/assistant`} aria-label={t("Assistant")} title={t("Assistant")} aria-current={at === "assistant" ? "page" : undefined} className={`${ROW} ${at === "assistant" ? HERE : REST}`}>
        <Orb className="-ml-1 h-7 w-7" />
        <span className={`-ml-1 ${CAPTION}`}>{t("Assistant")}</span>
      </Link>
      {before.map((p) => row(p))}
      <button type="button" aria-expanded={unfolded} aria-label={t("Design studios")} title={t("Design studios")} onClick={() => setUnfolded(!unfolded)} className={`${ROW} ${at === "design" ? HERE : REST}`}>
        <Icon name="design" />
        <span className={`flex-1 ${CAPTION}`}>{t("Design studios")}</span>
        <span aria-hidden="true" className={`transition-transform ${CAPTION} ${unfolded ? "" : "rotate-180"}`}>⌃</span>
      </button>
      {unfolded && <div className="ml-5 border-l border-forge-surface-border pl-2 group-data-[slim]/side:ml-0 group-data-[slim]/side:border-0 group-data-[slim]/side:pl-0">{studios.map((p) => row(p, true))}</div>}
      {after.map((p) => row(p))}
    </div>
  );
}

/** The main navigation: a labelled sidebar for a signed-in person on a wide screen, a bar across
 * the top otherwise. The dialog is outside both because their backdrop filter would hold the
 * dialog's fixed overlay inside them. */
export function Dock() {
  const [aboutOpen, setAboutOpen] = useState(false);
  const { t } = useLanguage();
  const dockAction = useDockAction();
  const auth = useOptionalAuth();
  const signedIn = auth?.status === "authenticated";
  const venture = useCurrentVenture();
  const palette = useCommandCapsule();
  // The studios need the width, so the sidebar is slim there until someone widens it.
  const [params] = useSearchParams();
  const [wide, setWide] = useState<boolean | null>(null);
  const slim = !(wide ?? params.get("tab") !== "design");

  const row = (to: string, icon: IconName, label: string, name: string) => (
    <NavLink end to={to} aria-label={name} title={t(label)} className={({ isActive }) => `${ROW} ${isActive ? HERE : REST}`}>
      <Icon name={icon} />
      <span className={CAPTION}>{t(label)}</span>
    </NavLink>
  );
  const barItem = (to: string, icon: IconName, label: string, name: string) => (
    <NavLink end to={to} aria-label={name} className={({ isActive }) => `${BAR_ITEM} ${isActive ? "bg-forge-accent/[.16] !text-forge-accent" : ""}`}>
      <Icon name={icon} />
      <span className="hidden lg:inline">{t(label)}</span>
    </NavLink>
  );
  const about = (className: string, caption: string) => (
    <button type="button" onClick={() => setAboutOpen(true)} aria-label="About the model and documentation" className={className}>
      <Icon name="about" />
      <span className={caption}>{t("About")}</span>
    </button>
  );
  const pageAction = (className: string, caption: string) => dockAction && (
    <button type="button" onClick={dockAction.onClick} aria-label={dockAction.label} title={dockAction.label} className={className}>
      {dockAction.icon}
      <span className={caption}>{dockAction.label}</span>
    </button>
  );
  const name = auth?.user?.display_name ?? "";

  return (
    <>
      {signedIn && (
        <nav aria-label="Main" data-slim={slim || undefined} className="brushed group/side sticky top-0 z-40 hidden h-[100dvh] w-60 shrink-0 data-[slim]:w-[4.75rem] flex-col border-r border-forge-surface-border backdrop-blur-xl lg:flex print:!hidden">
          <Wordmark to="/home" label="VentureForgeAI home" className="px-5 pb-4 pt-5 [&>span:last-child]:group-data-[slim]/side:hidden" />
          <div className="min-h-0 flex-1 overflow-y-auto px-3 pb-3 [scrollbar-width:thin]">
            {row("/home", "home", "Home", "Home")}
            {row("/ventures", "ventures", "Ventures", "My ventures and the assistant")}
            {row("/network", "network", "Network", "Network and marketplace")}
            {row("/history", "history", "History", "Your venture history")}
            <button type="button" onClick={palette.open} aria-label={`${t("Search")} (Ctrl K)`} title={`${t("Search")} (Ctrl K)`} className={`${ROW} ${REST}`}>
              <Icon name="search" />
              <span className={`flex-1 ${CAPTION}`}>{t("Search")}</span>
              <kbd className="rounded group-data-[slim]/side:hidden border border-forge-surface-border px-1.5 font-forge-sans text-[11px] text-forge-text-tertiary">Ctrl K</kbd>
            </button>
            {pageAction(`${ROW} ${REST}`, CAPTION)}
            {venture && <VentureSection {...venture} />}
          </div>
          <div className="space-y-2 border-t border-forge-surface-border p-3">
            <button type="button" aria-expanded={!slim} aria-label={t(slim ? "Widen the menu" : "Narrow the menu")} title={t(slim ? "Widen the menu" : "Narrow the menu")} onClick={() => setWide(slim)} className="metal-silver !absolute -right-3.5 top-6 grid h-7 w-7 place-items-center rounded-full">
              <Icon name="arrow" className={`h-3.5 w-3.5 ${slim ? "" : "rotate-180"}`} />
            </button>
            <div className="flex items-center gap-2 group-data-[slim]/side:hidden">
              <ThemeToggle />
              <LanguageSelector />
            </div>
            <div className="flex items-center gap-1">
              <NavLink to="/account" aria-label="Your account" className={({ isActive }) => `flex min-w-0 flex-1 items-center gap-3 rounded-forge-md p-1.5 ${isActive ? "bg-forge-accent/[.16]" : "hover:bg-forge-text/[.07]"}`}>
                <span aria-hidden="true" className="metal-gold grid h-9 w-9 shrink-0 place-items-center rounded-full text-forge-2 font-bold uppercase">{name.charAt(0)}</span>
                <span className="min-w-0 group-data-[slim]/side:hidden">
                  <span className="block truncate text-forge-2 font-semibold text-forge-text">{name}</span>
                  <span className="block truncate text-forge-1 text-forge-text-tertiary first-letter:uppercase">{t(auth?.user?.primary_role ?? "")}</span>
                </span>
              </NavLink>
              {about(`${BAR_ITEM} group-data-[slim]/side:hidden`, "sr-only")}
            </div>
          </div>
        </nav>
      )}
      <nav aria-label="Main" className={`metal-bar fixed inset-x-0 top-0 z-40 flex h-14 items-center gap-1 border-b border-forge-surface-border px-2 sm:px-4 print:hidden ${signedIn ? "lg:hidden" : ""}`}>
        <Wordmark to={signedIn ? "/home" : "/"} label="VentureForgeAI home" className="mr-auto [&>span:last-child]:hidden sm:[&>span:last-child]:inline" />
        {signedIn && barItem("/home", "home", "Home", "Home")}
        {signedIn && barItem("/ventures", "ventures", "Ventures", "My ventures and the assistant")}
        {signedIn && barItem("/network", "network", "Network", "Network and marketplace")}
        {barItem("/history", "history", "History", "Your venture history")}
        {pageAction(BAR_ITEM, "sr-only")}
        {about(`${BAR_ITEM} hidden sm:flex`, "sr-only")}
        {signedIn ? barItem("/account", "account", "Account", "Your account") : barItem("/sign-in", "account", "Sign in", "Sign in")}
        <div className={`items-center gap-2 ${signedIn ? "hidden sm:flex" : "flex"}`}>
          <ThemeToggle />
          <LanguageSelector />
        </div>
      </nav>
      <AboutModelModal open={aboutOpen} onClose={() => setAboutOpen(false)} />
    </>
  );
}
