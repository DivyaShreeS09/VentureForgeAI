/** The places inside a venture, shared by the navigation, the home tiles and the palette. */
export type Space = "overview" | "research" | "design" | "finance" | "launch";
export type Studio = "space" | "product" | "software";

/** Where each `?tab=` value leads. Earlier names (checkup, execution, papers) still work. */
export const FROM_TAB: Record<string, [Space, string]> = {
  overview: ["overview", "summary"], checkup: ["overview", "summary"], blueprint: ["overview", "blueprint"],
  research: ["research", "publications"], publications: ["research", "publications"], papers: ["research", "publications"], patents: ["research", "patents"], readiness: ["research", "readiness"],
  location: ["research", "location"], evidence: ["research", "evidence"],
  design: ["design", ""],
  finance: ["finance", "plan"], procurement: ["finance", "procurement"],
  launch: ["launch", ""], execution: ["launch", ""],
};

/** `group` is the part of building a venture a place belongs to. */
export interface Place { id: string; label: string; icon: string; tab: string; studio?: Studio; group?: string }

export const PLACES: Place[] = [
  { id: "overview", label: "Overview", icon: "checkup", tab: "overview" },
  { id: "blueprint", label: "Blueprint", icon: "evidence", tab: "blueprint" },
  { id: "location", label: "Location", icon: "location", tab: "location", group: "Check the idea" },
  { id: "research", label: "Research", icon: "research", tab: "research", group: "Check the idea" },
  { id: "space", label: "Physical (3D)", icon: "design", tab: "design", studio: "space" },
  { id: "product", label: "Product", icon: "product", tab: "design", studio: "product" },
  { id: "software", label: "Software", icon: "software", tab: "design", studio: "software" },
  { id: "finance", label: "Finance", icon: "finance", tab: "finance", group: "Plan the money" },
  { id: "procurement", label: "Procurement", icon: "procurement", tab: "procurement", group: "Plan the money" },
  { id: "launch", label: "Launch plan", icon: "execution", tab: "launch", group: "Launch it" },
];

export const placeUrl = (ventureId: string, place: Place) => `/ventures/${ventureId}/plan?tab=${place.tab}${place.studio ? `&studio=${place.studio}` : ""}`;

/** The place an address shows. The studio is unknown until one is chosen or found saved. */
export function placeAt(search: URLSearchParams): string {
  const [space, part] = FROM_TAB[search.get("tab") ?? ""] ?? FROM_TAB.overview;
  if (space === "design") return search.get("studio") ?? "design";
  if (space === "launch") return "launch";
  return part === "blueprint" || part === "location" || part === "procurement" ? part : space;
}

/** Parts of Research that are named on their own. */
const PARTS: Record<string, string> = { evidence: "Evidence", patents: "Patents", readiness: "Technology readiness" };

/** The name in the navigation of the place a `?tab=` value opens. */
export const placeLabel = (tab: string) => PARTS[tab] ?? PLACES.find((p) => p.id === placeAt(new URLSearchParams({ tab })))?.label ?? "Design studios";
