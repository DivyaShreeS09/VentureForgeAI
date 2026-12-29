import type { Issue } from "./design";
import type { DesignNeed } from "./product";

export type ComponentType =
  | "heading" | "text" | "button" | "input" | "image" | "list" | "card" | "table" | "form"
  | "tabs" | "navbar" | "sidebar" | "dialog" | "stat";
export type Width = "full" | "half" | "third";

export interface UiComponent {
  id: string;
  type: ComponentType;
  text: string;
  placeholder: string;
  items: string[];
  /** Example rows of a table, with cells separated by "|". */
  rows?: string[];
  target: string | null;
  width: Width;
  style: "primary" | "secondary" | "plain";
  required: boolean;
  /** Shows only while the screen has nothing yet, or something failed. */
  state?: "" | "empty" | "error";
}
export interface Screen { id: string; name: string; route: string; /** Who uses it; empty for everybody. */ role?: string; components: UiComponent[] }
export interface Journey { id: string; name: string; steps: string[] }
export interface Requirement { id: string; title: string; priority: "must" | "should" | "could"; screens: string[] }
export interface Entity { id: string; name: string; fields: string[]; links: { to: string; kind: "has_one" | "has_many" | "many_to_many" }[] }
export type ServiceKind = "app" | "api" | "database" | "queue" | "external";
export interface Service { id: string; name: string; kind: ServiceKind; tech: string; uses: string[] }
export interface StackChoice { layer: string; choice: string; why: string }
export interface SoftwareDoc {
  name: string;
  platform: "web" | "mobile" | "both";
  start: string | null;
  screens: Screen[];
  journeys: Journey[];
  navigation: { kind: "none" | "top" | "tabs"; items: { label: string; screen: string }[] };
  requirements: Requirement[];
  entities: Entity[];
  services: Service[];
  stack: StackChoice[];
}
export interface SoftwareProposal {
  status: string;
  kind: string;
  instruction: string;
  base_version: number;
  document: SoftwareDoc;
  applied: string[];
  refused: { reason: string }[];
  issues: Issue[];
}
export interface SoftwareView {
  saved: { version: number; created_at: string; summary: string } | null;
  document: SoftwareDoc | null;
  issues: Issue[];
  versions: { version: number; created_at: string; summary: string }[];
  proposal: SoftwareProposal | null;
  /** What it needs besides screens, and whether the design has it. */
  needs?: DesignNeed[];
}
