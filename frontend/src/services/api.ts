import type { Product, ProductBill, ProductVariantTable, ProductView } from "../types/product";
import type { Feedback, Listing, NetMessage, NetRequest, Profile, SavedSupplier } from "../types/network";
import type { CheckupItem, EvidenceDetails, EvidenceItem, EvidenceList, HistoryRow, PatentSearch, ReadinessDoc, ReadinessView, ReviewPack, RoleHome } from "../types/workspace";
import type { ExecutionDoc, ExecutionView } from "../types/execution";
import type { SoftwareDoc, SoftwareView } from "../types/software";
import type {
  AssistantStatus,
  Capability,
  ChatMessage,
  ConversationDetail,
  ConversationSummary,
  Fact,
  MemoryChange,
  Member,
  Preferences,
  StreamEvent,
  VentureSummary,
} from "../types/assistant";
import type { AuthSessionResponse, AuthUser, RegisterPayload, Role } from "../types/auth";
import type {
  Analysis,
  CompanyMetrics,
  CustomerRFMInput,
  FundingAnswers,
  Discovery,
  MarketEvidence,
  ModelStatus,
  RevenueAssumptions,
  Startup,
  Understanding,
  VentureGuide,
  SystemStatus,
  TaxonomyResponse,
} from "../types/api";
import type {
  Position,
  FinanceDocument,
  FinanceResult,
  LocationRequest,
  LocationResult,
  PlaceCategory,
  PlanView,
  ProcurementDocument,
  ProcurementResult,
  PublicationSearch,
  SavedSearch,
  SavedSearchSummary,
  Signals, BlueprintVersion, BlueprintView, KeptSource } from "../types/planning";
import type { Brief, Catalogue, DesignView, Issue, ProcurementProposal, Scene } from "../types/design";

// The session cookie is host-scoped, so by default the API is addressed through the same
// hostname the page was opened with ("localhost" and "127.0.0.1" are different sites).
export const BASE_URL =
  import.meta.env.VITE_API_BASE_URL ??
  `http://${typeof window === "undefined" ? "localhost" : window.location.hostname || "localhost"}:8000/api/v1`;

/** The public online version, where a hosted model answers instead of one on this computer. */
export const HOSTED = import.meta.env.VITE_HOSTED === "1";

export class ApiError extends Error {
  status: number;
  detail: unknown;
  /** The version saved meanwhile, when a save was refused because of it. */
  version?: number;

  constructor(status: number, detail: unknown, version?: number) {
    super(typeof detail === "string" ? detail : `Request failed with status ${status}`);
    this.status = status;
    this.detail = detail;
    this.version = version;
  }
}

// The free online server sleeps when idle and takes about a minute to wake.
const REQUEST_TIMEOUT_MS = HOSTED ? 110_000 : 60_000;
const RETRY_MS = 90_000;
const UNREACHABLE = HOSTED
  ? "The server is waking up. Please try again in a minute."
  : "Could not reach the server. Check that the backend is running.";
// Drafts and edits written by the local model, which may first have to load.
const MODEL_TIMEOUT_MS = 150_000;

// The CSRF token comes back with every session response and is echoed on state-changing calls.
let csrfToken: string | null = null;
let unauthorizedHandler: (() => void) | null = null;

export function setCsrfToken(token: string | null): void {
  csrfToken = token;
}

/** Called when a non-auth request is rejected with 401 (the session ended or expired). */
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

let keepMine: () => boolean = () => false;

/** Asked when someone saved a newer version meanwhile: whether to save this one on top of it. */
export function setConflictQuestion(ask: () => boolean): void {
  keepMine = ask;
}

/** Saves a versioned record. `base` is the version on screen (0: none saved yet), so a change
 * made elsewhere since is never covered up without asking. */
async function save<T>(path: string, body: unknown, base: number, method = "PUT"): Promise<T> {
  const put = (version: number) => request<T>(path, { method, ...jsonBody(body), headers: { "X-Base-Version": String(version) } });
  try {
    return await put(base);
  } catch (error) {
    // On top of the version the question was about, so a third save in between is asked about too.
    if (error instanceof ApiError && error.version !== undefined && keepMine()) return put(error.version);
    throw error;
  }
}

/** Online, reading is tried again while the host itself (not this API) reports the server away. */
async function request<T>(path: string, options?: RequestInit, timeoutMs = REQUEST_TIMEOUT_MS): Promise<T> {
  const retryUntil = Date.now() + (HOSTED && !options?.method ? RETRY_MS : 0);
  for (;;) {
    try {
      return await requestOnce<T>(path, options, timeoutMs);
    } catch (error) {
      if (!(error instanceof ApiError && error.detail === UNREACHABLE) || Date.now() >= retryUntil) throw error;
      await new Promise((resolve) => setTimeout(resolve, 2_000));
    }
  }
}

async function requestOnce<T>(path: string, options: RequestInit | undefined, timeoutMs: number): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  let response: Response | undefined;
  try {
    const method = (options?.method ?? "GET").toUpperCase();
    const csrf: Record<string, string> = method !== "GET" && csrfToken ? { "X-CSRF-Token": csrfToken } : {};
    response = await fetch(`${BASE_URL}${path}`, {
      ...options,
      credentials: "include",
      headers: { "Content-Type": "application/json", ...csrf, ...options?.headers },
      signal: controller.signal,
    });
    if (response.status === 401 && !path.startsWith("/auth/")) unauthorizedHandler?.();
    if (!response.ok) {
      let detail: unknown;
      let version: number | undefined;
      try {
        const body = await response.json();
        detail = body.detail ?? body;
        version = body.version;
      } catch {
        detail = HOSTED && response.status >= 502 ? UNREACHABLE : response.statusText || `Server request failed (HTTP ${response.status}).`;
      }
      throw new ApiError(response.status, detail, version);
    }
    if (response.status === 204) return undefined as T;
    try {
      return (await response.json()) as T;
    } catch {
      throw new ApiError(response.status, "The server returned an invalid response. Please try again.");
    }
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError(response?.status ?? 0, "The request took too long to respond. Please try again.");
    }
    if (response) throw new ApiError(response.status, "The server response could not be read.");
    throw new ApiError(0, UNREACHABLE);
  } finally {
    clearTimeout(timeout);
  }
}

export function createStartup(payload: {
  name: string;
  description: string;
  funding_answers: FundingAnswers;
  company_metrics?: CompanyMetrics;
  revenue_assumptions?: RevenueAssumptions;
  market_evidence?: MarketEvidence;
  customer_rfm?: CustomerRFMInput | null;
}): Promise<Startup> {
  return request<Startup>("/startups", { method: "POST", body: JSON.stringify(payload) });
}

export function getStartup(startupId: string): Promise<Startup> {
  return request<Startup>(`/startups/${startupId}`);
}

export function analyzeStartup(startupId: string): Promise<Analysis> {
  return request<Analysis>(`/startups/${startupId}/analyze`, { method: "POST" });
}

export function updateStartup(startupId: string, name: string, description: string, discovery?: Discovery): Promise<Startup> {
  return request<Startup>(`/startups/${startupId}`, { method: "PUT", body: JSON.stringify({ name, description, discovery }) });
}

export function getGuide(startupId: string): Promise<VentureGuide> {
  return request<VentureGuide>(`/startups/${startupId}/guide`);
}

/** What the platform makes of an idea before anything is saved. */
export function understandIdea(description: string, discovery: Discovery): Promise<Understanding> {
  return request<Understanding>("/startups/understand", { method: "POST", body: JSON.stringify({ description, discovery }) });
}

export function getAnalysis(analysisId: string): Promise<Analysis> {
  return request<Analysis>(`/analyses/${analysisId}`);
}

/** Act IV (The Forging) — Server-Sent Events URL for the real, incrementally-persisted analysis
 * row (see backend/app/api/v1/analyses.py's `stream_analysis_events`). Returns a URL rather than
 * a Promise since this is consumed by the browser's native `EventSource`, not `fetch` — see
 * hooks/useAnalysisProgress.ts. */
export function analysisEventsUrl(analysisId: string): string {
  return `${BASE_URL}/analyses/${analysisId}/events`;
}

/** Founder-submitted correction to venture_positioning only, from the controlled taxonomy list —
 * see backend/app/api/v1/analyses.py's `/industry-correction` route. Never touches model_category. */
export function correctIndustry(
  analysisId: string,
  payload: { primary_domain: string; secondary_domains?: string[] },
): Promise<Analysis> {
  return request<Analysis>(`/analyses/${analysisId}/industry-correction`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** Live controlled-taxonomy listing — the source of truth for the positioning-correction domain
 * dropdown. See backend/app/api/v1/taxonomy.py. */
export function getTaxonomy(): Promise<TaxonomyResponse> {
  return request<TaxonomyResponse>("/taxonomy");
}

export function getModelsStatus(): Promise<ModelStatus> {
  return request<ModelStatus>("/models/status");
}

/** Development-only. Returns null (rather than throwing) on a 404, since that's the expected
 * response in production — the overlay component treats null as "signal unavailable", not an
 * error to surface. */
export async function getSystemStatus(): Promise<SystemStatus | null> {
  if (import.meta.env.PROD) return null;
  try {
    return await request<SystemStatus>("/system/status");
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}

function rememberSession(session: AuthSessionResponse): AuthSessionResponse {
  csrfToken = session.csrf_token;
  return session;
}

export function register(payload: RegisterPayload): Promise<AuthSessionResponse> {
  return request<AuthSessionResponse>("/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  }).then(rememberSession);
}

export function login(email: string, password: string): Promise<AuthSessionResponse> {
  return request<AuthSessionResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  }).then(rememberSession);
}

export function recoverAccount(
  email: string,
  recovery_code: string,
  new_password: string,
): Promise<AuthSessionResponse> {
  return request<AuthSessionResponse>("/auth/recover", {
    method: "POST",
    body: JSON.stringify({ email, recovery_code, new_password }),
  }).then(rememberSession);
}

/** Resolves to the current session, or null when nobody is signed in. */
export async function getSession(): Promise<AuthSessionResponse | null> {
  try {
    return rememberSession(await request<AuthSessionResponse>("/auth/me"));
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) return null;
    throw err;
  }
}

export async function logout(): Promise<void> {
  try {
    await request<void>("/auth/logout", { method: "POST" });
  } finally {
    csrfToken = null;
  }
}

export function changePassword(current_password: string, new_password: string): Promise<void> {
  return request<void>("/auth/password", {
    method: "POST",
    body: JSON.stringify({ current_password, new_password }),
  });
}

export function updateRoles(primary_role: Role, roles: Role[]): Promise<AuthUser> {
  return request<AuthUser>("/auth/roles", {
    method: "PUT",
    body: JSON.stringify({ primary_role, roles }),
  });
}

export async function deleteAccount(password: string): Promise<void> {
  await request<void>("/auth/delete-account", {
    method: "POST",
    body: JSON.stringify({ password }),
  });
  csrfToken = null;
}

// --- ventures, sharing, memory and the assistant ---------------------------------------------

export function listVentures(): Promise<VentureSummary[]> {
  return request<VentureSummary[]>("/startups?limit=100");
}

/** A venture with just a name and a short description; everything else is learned in chat. */
export function createVenture(name: string, description: string): Promise<Startup> {
  return request<Startup>("/startups", { method: "POST", body: JSON.stringify({ name, description }) });
}

export function listMembers(startupId: string): Promise<Member[]> {
  return request<Member[]>(`/startups/${startupId}/members`);
}

export function shareVenture(startupId: string, email: string, access: "viewer" | "editor"): Promise<Member> {
  return request<Member>(`/startups/${startupId}/members`, { method: "PUT", body: JSON.stringify({ email, access }) });
}

export function revokeMember(startupId: string, userId: string): Promise<void> {
  return request<void>(`/startups/${startupId}/members/${userId}`, { method: "DELETE" });
}

export function listMemory(startupId: string): Promise<Fact[]> {
  return request<Fact[]>(`/startups/${startupId}/memory`);
}

export function saveMemory(startupId: string, key: string, value: string): Promise<Fact> {
  return request<Fact>(`/startups/${startupId}/memory/${encodeURIComponent(key)}`, {
    method: "PUT",
    body: JSON.stringify({ value }),
  });
}

export function confirmMemory(startupId: string, key: string): Promise<Fact> {
  return request<Fact>(`/startups/${startupId}/memory/${encodeURIComponent(key)}/confirm`, { method: "POST" });
}

export function memoryHistory(startupId: string, key: string): Promise<Fact[]> {
  return request<Fact[]>(`/startups/${startupId}/memory/${encodeURIComponent(key)}/history`);
}

export function listMemoryChanges(startupId: string): Promise<MemoryChange[]> {
  return request<MemoryChange[]>(`/startups/${startupId}/memory-changes`);
}

export function applyMemoryChange(startupId: string, id: string): Promise<Fact> {
  return request<Fact>(`/startups/${startupId}/memory-changes/${id}/apply`, { method: "POST" });
}

export function dismissMemoryChange(startupId: string, id: string): Promise<void> {
  return request<void>(`/startups/${startupId}/memory-changes/${id}/dismiss`, { method: "POST" });
}

export function restoreMemory(startupId: string, key: string, version: number): Promise<Fact> {
  return request<Fact>(`/startups/${startupId}/memory/${encodeURIComponent(key)}/restore/${version}`, { method: "POST" });
}

export function deleteMemory(startupId: string, key: string): Promise<void> {
  return request<void>(`/startups/${startupId}/memory/${encodeURIComponent(key)}`, { method: "DELETE" });
}

export function getAssistantStatus(): Promise<AssistantStatus> {
  return request<AssistantStatus>("/assistant/status");
}

export function listCapabilities(): Promise<Capability[]> {
  return request<Capability[]>("/assistant/capabilities");
}

export function getPreferences(): Promise<Preferences> {
  return request<Preferences>("/assistant/preferences");
}

export function setPreferences(preferences: Preferences): Promise<Preferences> {
  return request<Preferences>("/assistant/preferences", { method: "PUT", body: JSON.stringify(preferences) });
}

export function listConversations(startupId: string): Promise<ConversationSummary[]> {
  return request<ConversationSummary[]>(`/startups/${startupId}/conversations`);
}

export function createConversation(startupId: string): Promise<ConversationSummary> {
  return request<ConversationSummary>(`/startups/${startupId}/conversations`, { method: "POST" });
}

export function getConversation(conversationId: string): Promise<ConversationDetail> {
  return request<ConversationDetail>(`/conversations/${conversationId}`);
}

export function deleteConversation(conversationId: string): Promise<void> {
  return request<void>(`/conversations/${conversationId}`, { method: "DELETE" });
}

export function cancelTurn(conversationId: string): Promise<void> {
  return request<void>(`/conversations/${conversationId}/cancel`, { method: "POST" });
}

export function decideApproval(conversationId: string, callId: string, approve: boolean): Promise<ChatMessage> {
  return request<ChatMessage>(`/conversations/${conversationId}/approvals/${callId}`, {
    method: "POST",
    body: JSON.stringify({ approve }),
  });
}

/** Reads server-sent events from a response body, calling `onEvent` for each complete event.
 * Exported for tests; events may arrive split across chunks. */
export async function readEventStream(
  body: ReadableStream<Uint8Array>,
  onEvent: (event: StreamEvent) => void,
): Promise<void> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let boundary = buffer.indexOf("\n\n");
    while (boundary >= 0) {
      const block = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const data = block.split("\n").find((line) => line.startsWith("data: "));
      if (data) onEvent(JSON.parse(data.slice(6)) as StreamEvent);
      boundary = buffer.indexOf("\n\n");
    }
  }
}

async function streamPost(
  path: string,
  body: unknown,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${BASE_URL}${path}`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(csrfToken ? { "X-CSRF-Token": csrfToken } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  }).catch(() => {
    throw new ApiError(0, UNREACHABLE);
  });
  if (response.status === 401) unauthorizedHandler?.();
  if (!response.ok || !response.body) {
    let detail: unknown = response.statusText || `Request failed (HTTP ${response.status}).`;
    try {
      const parsed = await response.json();
      detail = parsed.detail ?? detail;
    } catch {
      /* keep the status text */
    }
    throw new ApiError(response.status, detail);
  }
  await readEventStream(response.body, onEvent);
}

/** Send a message and stream the reply. Resolves when the stream ends; aborting `signal` closes
 * the connection, which also stops generation on the server. */
export function streamMessage(
  conversationId: string,
  text: string,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  return streamPost(`/conversations/${conversationId}/messages`, { text }, onEvent, signal);
}

/** Continue an interrupted or failed reply; finished tool calls are reused, not run again. */
export function resumeRun(
  conversationId: string,
  runId: string,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  return streamPost(`/conversations/${conversationId}/runs/${runId}/resume`, undefined, onEvent, signal);
}

// --- finance, procurement, location and research ----------------------------------------------


const jsonBody = (body: unknown) => ({ body: JSON.stringify(body) });

export function getFinance(id: string): Promise<PlanView<FinanceDocument, FinanceResult>> {
  return request(`/startups/${id}/finance`);
}
export function calculateFinance(id: string, doc: FinanceDocument): Promise<{ result: FinanceResult; summary: string }> {
  return request(`/startups/${id}/finance/calculate`, { method: "POST", ...jsonBody(doc) });
}
export function saveFinance(id: string, doc: FinanceDocument, base: number): Promise<PlanView<FinanceDocument, FinanceResult>> {
  return save(`/startups/${id}/finance`, doc, base);
}
export function restoreFinance(id: string, version: number): Promise<PlanView<FinanceDocument, FinanceResult>> {
  return request(`/startups/${id}/finance/restore/${version}`, { method: "POST" });
}
export function getProcurement(id: string): Promise<PlanView<ProcurementDocument, ProcurementResult>> {
  return request(`/startups/${id}/procurement`);
}
/** The same totals a save would give, for a draft; nothing is stored. */
export const getBlueprint = (id: string) => request<BlueprintView>(`/startups/${id}/blueprint`);
export const saveBlueprint = (id: string, introduction: string, summary: string, base: number) =>
  save<BlueprintView>(`/startups/${id}/blueprint/versions`, { introduction, summary }, base, "POST");
export const suggestIdeas = (id: string) => request<BlueprintView>(`/startups/${id}/blueprint/ideas`, { method: "POST" });
export const getBlueprintVersion = (id: string, version: number) => request<BlueprintVersion>(`/startups/${id}/blueprint/versions/${version}`);
type SavedSources = { items: KeptSource[]; version: number };
export const getSources = (id: string) => request<SavedSources>(`/startups/${id}/sources`);
export const saveSources = (id: string, items: KeptSource[], base: number) => save<SavedSources>(`/startups/${id}/sources`, { items }, base);
export function calculateProcurement(id: string, doc: ProcurementDocument): Promise<{ result: ProcurementResult }> {
  return request(`/startups/${id}/procurement/calculate`, { method: "POST", ...jsonBody(doc) });
}
export function saveProcurement(
  id: string,
  doc: ProcurementDocument,
  base: number,
): Promise<PlanView<ProcurementDocument, ProcurementResult>> {
  return save(`/startups/${id}/procurement`, doc, base);
}
export function listPlaceCategories(id: string): Promise<{ categories: PlaceCategory[]; roles: string[]; offline_data?: { data_as_of: string | null } | null }> {
  return request(`/startups/${id}/location/categories`);
}
/** Kinds of place for the text given, or for what the venture has already recorded. */
export function suggestSignals(id: string, description = ""): Promise<{ signals: Signals; description?: string }> {
  return request(`/startups/${id}/location/suggest`, { method: "POST", ...jsonBody({ description }) });
}
export function searchLocations(id: string, body: LocationRequest): Promise<LocationResult> {
  return request(`/startups/${id}/location/search`, { method: "POST", ...jsonBody(body) });
}
export function listSavedSearches(id: string): Promise<SavedSearchSummary[]> {
  return request(`/startups/${id}/location/searches`);
}
export function getSavedSearch(id: string, name: string): Promise<SavedSearch> {
  return request(`/startups/${id}/location/searches/${encodeURIComponent(name)}`);
}
export function saveSearch(id: string, name: string, body: LocationRequest, base: number): Promise<SavedSearch> {
  return save(`/startups/${id}/location/searches/${encodeURIComponent(name)}`, body, base);
}
export function deleteSavedSearch(id: string, name: string): Promise<void> {
  return request(`/startups/${id}/location/searches/${encodeURIComponent(name)}`, { method: "DELETE" });
}
export function searchPatents(id: string, q: string): Promise<PatentSearch> {
  return request(`/startups/${id}/research/patents?q=${encodeURIComponent(q)}`, undefined, 70_000);
}
export function getCheckup(id: string): Promise<{ checks: CheckupItem[]; note: string; position?: Position }> {
  return request(`/startups/${id}/checkup`);
}
export function getReadiness(id: string): Promise<ReadinessView> {
  return request(`/startups/${id}/research/readiness`);
}
export function saveReadiness(id: string, doc: ReadinessDoc, base: number): Promise<ReadinessView> {
  return save(`/startups/${id}/research/readiness`, doc, base);
}
/** Downloads go through the browser with the session cookie; the server sends them as attachments. */
export const ventureExportUrl = (id: string) => `${BASE_URL}/startups/${id}/export`;

// --- evidence ----------------------------------------------------------------------------------

export const listEvidence = (id: string) => request<EvidenceList>(`/startups/${id}/evidence`);
/** The file is sent as it is; its name travels percent-encoded in a header. */
export const uploadEvidence = (id: string, file: File) =>
  request<EvidenceItem>(`/startups/${id}/evidence`, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream", "X-Filename": encodeURIComponent(file.name) },
    body: file,
  }, 120_000);
export const describeEvidence = (id: string, evidenceId: string, details: EvidenceDetails) =>
  request<EvidenceItem>(`/startups/${id}/evidence/${evidenceId}`, { method: "PUT", ...jsonBody(details) });
export const deleteEvidence = (id: string, evidenceId: string) =>
  request<void>(`/startups/${id}/evidence/${evidenceId}`, { method: "DELETE" });
export const evidenceFileUrl = (id: string, evidenceId: string) => `${BASE_URL}/startups/${id}/evidence/${evidenceId}/file`;

export function searchPublications(id: string, q: string): Promise<PublicationSearch> {
  return request(`/startups/${id}/research/publications?q=${encodeURIComponent(q)}`);
}

// --- design studio -----------------------------------------------------------------------------

export function getDesign(id: string): Promise<DesignView> {
  return request(`/startups/${id}/design`);
}
export function getDesignCatalogue(id: string): Promise<Catalogue> {
  return request(`/startups/${id}/design/catalogue`);
}
export function saveDesign(id: string, scene: Scene, summary: string, base: number): Promise<unknown> {
  return save(`/startups/${id}/design`, { scene, summary }, base);
}
export function restoreDesign(id: string, version: number): Promise<unknown> {
  return request(`/startups/${id}/design/restore/${version}`, { method: "POST" });
}
export function checkDesign(id: string, scene: Scene): Promise<{ issues: Issue[] }> {
  return request(`/startups/${id}/design/check`, { method: "POST", ...jsonBody({ scene }) });
}
export function generateDesign(id: string, body: { text?: string; brief?: Brief }): Promise<unknown> {
  return request(`/startups/${id}/design/generate`, { method: "POST", ...jsonBody(body) }, MODEL_TIMEOUT_MS);
}
export function editDesign(id: string, instruction: string): Promise<unknown> {
  return request(`/startups/${id}/design/edit`, { method: "POST", ...jsonBody({ instruction }) }, MODEL_TIMEOUT_MS);
}
export const arrangeDesign = (id: string) => request<unknown>(`/startups/${id}/design/arrange`, { method: "POST" });
export function approveDesignProposal(id: string, baseVersion: number): Promise<DesignView> {
  return request(`/startups/${id}/design/proposal/approve`, { method: "POST", ...jsonBody({ base_version: baseVersion }) });
}
export function rejectDesignProposal(id: string): Promise<DesignView> {
  return request(`/startups/${id}/design/proposal/reject`, { method: "POST" });
}

export type DesignSource = "space" | "product";
export function getDesignProcurement(id: string, source: DesignSource = "space"): Promise<ProcurementProposal> {
  return request(`/startups/${id}/design/procurement?source=${source}`);
}
export function applyDesignProcurement(id: string, procurementVersion: number, items: string[], source: DesignSource = "space", purchaseTasks = false): Promise<ProcurementProposal & { tasks_added: string[] }> {
  return request(`/startups/${id}/design/procurement/apply`, { method: "POST", ...jsonBody({ procurement_version: procurementVersion, items, source, purchase_tasks: purchaseTasks }) });
}

/** One "Buy …" task per saved procurement item the launch plan lacks; returns the items added. */
export function addPurchaseTasks(id: string): Promise<{ added: string[] }> {
  return request(`/startups/${id}/procurement/purchase-tasks`, { method: "POST" });
}

// --- software design -------------------------------------------------------------------------

export function getSoftwareDesign(id: string): Promise<SoftwareView> {
  return request(`/startups/${id}/design/software`);
}
export function saveSoftwareDesign(id: string, document: SoftwareDoc, summary: string, base: number): Promise<SoftwareView> {
  return save(`/startups/${id}/design/software`, { document, summary }, base);
}
export function restoreSoftwareDesign(id: string, version: number): Promise<SoftwareView> {
  return request(`/startups/${id}/design/software/restore/${version}`, { method: "POST" });
}
export function startSoftwareDesign(id: string, text: string): Promise<unknown> {
  return request(`/startups/${id}/design/software/start`, { method: "POST", ...jsonBody({ text }) }, MODEL_TIMEOUT_MS);
}
export function editSoftwareDesign(id: string, instruction: string): Promise<unknown> {
  return request(`/startups/${id}/design/software/edit`, { method: "POST", ...jsonBody({ instruction }) }, MODEL_TIMEOUT_MS);
}
export function approveSoftwareProposal(id: string, baseVersion: number): Promise<SoftwareView> {
  return request(`/startups/${id}/design/software/proposal/approve`, { method: "POST", ...jsonBody({ base_version: baseVersion }) });
}
export function rejectSoftwareProposal(id: string): Promise<SoftwareView> {
  return request(`/startups/${id}/design/software/proposal/reject`, { method: "POST" });
}

export interface BuildPlan {
  milestones: { title: string; screens: string[]; hours: number }[];
  screens: { id: string; name: string; components: number; hours: number }[];
  total_hours: number;
  hourly_rate: number | null;
  cost: number | null;
  note: string;
}
export function getSoftwarePlan(id: string, hourlyRate: number | null): Promise<BuildPlan> {
  const rate = hourlyRate ? `?hourly_rate=${hourlyRate}` : "";
  return request(`/startups/${id}/design/software/plan${rate}`);
}
export function proposeSoftwarePlanTasks(id: string, hourlyRate: number | null): Promise<unknown> {
  return request(`/startups/${id}/design/software/plan/to-execution`, { method: "POST", ...jsonBody({ hourly_rate: hourlyRate }) });
}

// --- product design --------------------------------------------------------------------------

export function getProductDesign(id: string): Promise<ProductView> {
  return request(`/startups/${id}/design/product`);
}
export function saveProductDesign(id: string, document: Product, summary: string, base: number): Promise<ProductView> {
  return save(`/startups/${id}/design/product`, { document, summary }, base);
}
export function restoreProductDesign(id: string, version: number): Promise<ProductView> {
  return request(`/startups/${id}/design/product/restore/${version}`, { method: "POST" });
}
export function startProductDesign(id: string, text: string): Promise<unknown> {
  return request(`/startups/${id}/design/product/start`, { method: "POST", ...jsonBody({ text }) }, MODEL_TIMEOUT_MS);
}
export function editProductDesign(id: string, instruction: string): Promise<unknown> {
  return request(`/startups/${id}/design/product/edit`, { method: "POST", ...jsonBody({ instruction }) }, MODEL_TIMEOUT_MS);
}
export function approveProductProposal(id: string, baseVersion: number): Promise<ProductView> {
  return request(`/startups/${id}/design/product/proposal/approve`, { method: "POST", ...jsonBody({ base_version: baseVersion }) });
}
export function rejectProductProposal(id: string): Promise<ProductView> {
  return request(`/startups/${id}/design/product/proposal/reject`, { method: "POST" });
}

export function listProductVariants(id: string): Promise<ProductVariantTable> {
  return request(`/startups/${id}/design/product/variants`);
}
export function createProductVariant(id: string, name: string, copyOf?: string): Promise<{ key: string }> {
  return request(`/startups/${id}/design/product/variants`, { method: "POST", ...jsonBody({ name, copy_of: copyOf ?? null }) });
}
export function getProductVariant(id: string, key: string): Promise<{ key: string; version: number; document: Product; bill: ProductBill; issues: Issue[] }> {
  return request(`/startups/${id}/design/product/variants/${key}`);
}
export function saveProductVariant(id: string, key: string, document: Product, base: number): Promise<{ key: string; version: number }> {
  return save(`/startups/${id}/design/product/variants/${key}`, { document, summary: "Edited in the studio" }, base);
}
export function useProductVariant(id: string, key: string): Promise<ProductView> {
  return request(`/startups/${id}/design/product/variants/${key}/use`, { method: "POST" });
}

// --- execution ---------------------------------------------------------------------------------

export function getExecution(id: string): Promise<ExecutionView> {
  return request(`/startups/${id}/execution`);
}
export function saveExecution(id: string, document: ExecutionDoc, summary: string, base: number): Promise<ExecutionView> {
  return save(`/startups/${id}/execution`, { document, summary }, base);
}
export function startExecution(id: string, text: string): Promise<unknown> {
  return request(`/startups/${id}/execution/start`, { method: "POST", ...jsonBody({ text }) }, MODEL_TIMEOUT_MS);
}
export function editExecution(id: string, instruction: string): Promise<unknown> {
  return request(`/startups/${id}/execution/edit`, { method: "POST", ...jsonBody({ instruction }) }, MODEL_TIMEOUT_MS);
}
export function approveExecutionProposal(id: string, baseVersion: number): Promise<ExecutionView> {
  return request(`/startups/${id}/execution/proposal/approve`, { method: "POST", ...jsonBody({ base_version: baseVersion }) });
}
export function rejectExecutionProposal(id: string): Promise<ExecutionView> {
  return request(`/startups/${id}/execution/proposal/reject`, { method: "POST" });
}
export function restoreExecution(id: string, version: number): Promise<ExecutionView> {
  return request(`/startups/${id}/execution/restore/${version}`, { method: "POST" });
}

// --- network -----------------------------------------------------------------------------------

const qs = (params: Record<string, string>) => {
  const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString();
  return q ? `?${q}` : "";
};
export const getProfile = () => request<Profile>("/network/profile");
export const saveProfile = (body: Partial<Profile>) => request<Profile>("/network/profile", { method: "PUT", ...jsonBody(body) });
export const findPeople = (params: Record<string, string>) => request<Profile[]>(`/network/people${qs(params)}`);
export const getMatches = (listingId = "") => request<{ note: string; matches: Profile[] }>(`/network/matches${qs({ listing_id: listingId })}`);
export const findListings = (params: Record<string, string>) => request<Listing[]>(`/network/listings${qs(params)}`);
export const myListings = () => request<Listing[]>("/network/listings/mine");
export const createListing = (body: unknown) => request<Listing>("/network/listings", { method: "POST", ...jsonBody(body) });
export const editListing = (id: string, body: unknown) => request<Listing>(`/network/listings/${id}`, { method: "PATCH", ...jsonBody(body) });
export const summaryDraft = (startupId: string) => request<{ details: Record<string, string>; note: string }>(`/network/summary-draft/${startupId}`);
export const listRequests = () => request<NetRequest[]>("/network/requests");
export const sendRequest = (body: unknown) => request<NetRequest>("/network/requests", { method: "POST", ...jsonBody(body) });
export const respondRequest = (id: string, action: "accept" | "decline" | "withdraw") => request<NetRequest>(`/network/requests/${id}/respond/${action}`, { method: "POST" });
export const quoteRequest = (id: string, body: unknown) => request<NetRequest>(`/network/requests/${id}/quote`, { method: "POST", ...jsonBody(body) });
export const quoteToProcurement = (id: string, version: number) => request<NetRequest>(`/network/requests/${id}/to-procurement`, { method: "POST", ...jsonBody({ procurement_version: version }) });
export const shareThroughRequest = (id: string, startupId: string, access: "viewer" | "editor") => request<{ shared_with: string }>(`/network/requests/${id}/share`, { method: "POST", ...jsonBody({ startup_id: startupId, access }) });
export const getMessages = (id: string) => request<NetMessage[]>(`/network/requests/${id}/messages`);
export const sendMessage = (id: string, body: string) => request<NetMessage[]>(`/network/requests/${id}/messages`, { method: "POST", ...jsonBody({ body }) });
export const getFeedback = (id: string) => request<Feedback[]>(`/network/requests/${id}/feedback`);
export const addFeedback = (id: string, body: unknown) => request<Feedback>(`/network/requests/${id}/feedback`, { method: "POST", ...jsonBody(body) });
export const blockPerson = (userId: string) => request<unknown>(`/network/blocks/${userId}`, { method: "PUT" });
export const reportItem = (target_type: string, target_id: string, reason: string) => request<unknown>("/network/reports", { method: "POST", ...jsonBody({ target_type, target_id, reason }) });
export const openReports = () => request<{ id: string; target_type: string; target_id: string; reason: string }[]>("/network/moderation/reports");
export const resolveReport = (id: string, action: "dismiss" | "remove") => request<unknown>(`/network/moderation/reports/${id}/${action}`, { method: "POST" });
export const markFeedback = (id: string, feedbackId: string, actedOn: boolean) => request<Feedback>(`/network/requests/${id}/feedback/${feedbackId}`, { method: "PUT", ...jsonBody({ acted_on: actedOn }) });
export const savedSuppliers = () => request<SavedSupplier[]>("/network/saved-suppliers");
export const saveSupplier = (listingId: string, note = "") => request<SavedSupplier[]>(`/network/saved-suppliers/${listingId}`, { method: "PUT", ...jsonBody({ note }) });
export const removeSupplier = (listingId: string) => request<SavedSupplier[]>(`/network/saved-suppliers/${listingId}`, { method: "DELETE" });
export const getReviewPack = (requestId: string) => request<ReviewPack>(`/network/requests/${requestId}/review-pack`);
export const reviewFileUrl = (requestId: string, evidenceId: string) => `${BASE_URL}/network/requests/${requestId}/review-pack/${evidenceId}/file`;
export const getMyReviewPack = (listingId: string) => request<ReviewPack & { startup_id: string }>(`/network/listings/${listingId}/review-pack`);
export const setReviewPack = (listingId: string, finance: boolean, evidence: string[]) => request<ReviewPack>(`/network/listings/${listingId}/review-pack`, { method: "PUT", ...jsonBody({ finance, evidence }) });
export const getHistory = () => request<HistoryRow[]>("/history");
export const getHome = (role: string) => request<RoleHome>(`/home?role=${encodeURIComponent(role)}`);
export const procurementVersion = (startupId: string) => request<{ saved: { version: number } | null }>(`/startups/${startupId}/procurement`).then((p) => p.saved?.version ?? 0);

// --- local voice -------------------------------------------------------------------------------

export interface VoiceStatus { available: boolean; browser?: boolean; note: string; languages: Record<string, string> }
export const voiceStatus = () => request<VoiceStatus>("/voice/status");
/** The recording goes to this application's own server and is transcribed there. */
export const transcribe = (clip: Blob, language: string) =>
  request<{ text: string; language: string }>(
    `/voice/transcribe?language=${encodeURIComponent(language)}`,
    { method: "POST", headers: { "Content-Type": clip.type || "audio/webm" }, body: clip },
    180_000,
  );

// --- offline street map ------------------------------------------------------------------------

export interface BasemapArea { name: string; bbox: [number, number, number, number]; source: string; attribution: string }
export const basemapCoverage = () => request<{ areas: BasemapArea[] }>("/basemap");
export const basemapData = (name: string) =>
  request<GeoJSON.FeatureCollection>(`/basemap/${name}`, undefined, 120_000);
