import type { Issue } from "./design";

export type Row = Record<string, string | number | null | string[]>;
export interface ExecutionDoc {
  tasks: Row[];
  milestones: Row[];
  risks: Row[];
  actuals: Row[];
  feedback: Row[];
  experiments: Row[];
  decisions: Row[];
  reviews: Row[];
  legal: Row[];
  pitch: Record<string, string>;
}
export type CollectionName = Exclude<keyof ExecutionDoc, "pitch">;
export interface ExecutionSummary {
  this_week: { id: string; title: string; due: string | null; priority: string }[];
  /** Tasks someone marked blocked, and tasks an unfinished earlier task holds back; never both. */
  blocked: { id: string; title: string; kind: string; reason: string }[];
  waiting: { id: string; title: string; kind: string; reason: string }[];
  milestones: { id: string; title: string; due: string | null; tasks: number; done: number; percent: number | null }[];
  risks: { id: string; description: string; rating: number; status: string }[];
  variance: Record<string, number | null>[];
  note: string;
}
export interface ExecutionProposal {
  status: string;
  instruction: string;
  base_version: number;
  document: ExecutionDoc;
  applied: string[];
  refused: { reason: string }[];
}
export interface ExecutionView {
  saved: { version: number; created_at: string; summary: string } | null;
  document: ExecutionDoc | null;
  issues: Issue[];
  versions: { version: number; created_at: string; summary: string }[];
  proposal: ExecutionProposal | null;
  summary?: ExecutionSummary;
}
