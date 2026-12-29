export type Provenance =
  | "confirmed"
  | "user_provided"
  | "retrieved"
  | "calculated"
  | "ai_suggestion"
  | "assumption";

export interface Fact {
  id: string;
  key: string;
  kind: string;
  value: string;
  provenance: Provenance;
  source: string | null;
  quote: string | null;
  version: number;
  is_current: boolean;
  created_at: string;
}

/** A change to something the person already said, held until they decide. */
export interface MemoryChange {
  id: string;
  key: string;
  proposed_value: string;
  current_value: string;
  current_version: number;
  quote: string | null;
  status: string;
  created_at: string;
}

export interface VentureSummary {
  id: string;
  name: string;
  created_at: string;
  access: "owner" | "editor" | "viewer";
}

export interface Member {
  user_id: string;
  email: string;
  display_name: string;
  primary_role: string;
  access: "viewer" | "editor";
  created_at: string;
}

export interface ToolRecord {
  call_id: string;
  name: string;
  arguments: Record<string, unknown>;
  status: "ok" | "error" | "needs_approval" | "declined";
  summary: string | null;
  data: Record<string, unknown> | null;
  evidence: string[];
  error: string | null;
}

export interface RunStep {
  name: string;
  status: string;
  detail: string;
  at: string;
}

/** How an assistant message was produced (see backend/app/assistant/orchestrator.py). */
export interface RunInfo {
  id: string;
  status: "pending" | "running" | "waiting_for_confirmation" | "interrupted" | "failed" | "cancelled" | "completed";
  plan: { capabilities?: string[]; unavailable?: string[]; tools?: string[]; fallback?: boolean };
  steps: RunStep[];
  notes: string[];
  started_at: string;
  finished_at: string | null;
}

export interface Capability {
  key: string;
  title: string;
  summary: string;
  available: boolean;
  unavailable_reason: string;
}

export interface ChatMessage {
  id: string;
  seq: number;
  role: "user" | "assistant";
  content: string;
  status: "complete" | "cancelled" | "error" | "awaiting_approval";
  tool_calls: ToolRecord[];
  created_at: string;
  run?: RunInfo | null;
}

export interface ConversationSummary {
  id: string;
  startup_id: string;
  title: string;
  skipped_topics: string[];
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends ConversationSummary {
  summary: string;
  messages: ChatMessage[];
  records_changed_at?: string | null;
}

export interface Preferences {
  experience?: "beginner" | "experienced" | null;
  length?: "concise" | "detailed" | null;
}

export interface AssistantStatus {
  available: boolean;
  model: string;
  /** Messages leave the server for a hosted model. */
  hosted: boolean;
  /** Why it cannot answer; null while it can. */
  reason?: "off" | "used_up" | "unreachable" | null;
}

/** One event of a streamed turn (see backend/app/assistant/chat.py). */
export type StreamEvent =
  | { type: "start"; message_id: string }
  | { type: "memory"; facts: { key: string; value: string; provenance: Provenance; version: number }[] }
  | { type: "token"; text: string }
  | { type: "replace"; text: string }
  | { type: "tool"; call: ToolRecord }
  | ({ type: "step" } & RunStep)
  | { type: "note"; text: string }
  | { type: "proposals"; items: { id: string; key: string; proposed_value: string; current_value: string }[] }
  | { type: "done"; message_id: string; status: ChatMessage["status"] }
  | { type: "error"; code: "busy" | "model_unavailable" | "timeout" | "not_found"; message: string };
