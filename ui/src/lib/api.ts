export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export interface CitationItem {
  citation: string;
  doc_type: string;
  heading: string | null;
  score: number;
  source: string;
  last_updated: string | null;
  excerpt: string;
  url?: string;
}

export interface ChatResponse {
  answer: string;
  conversation_id?: string | null;
  detected_language: string;
  intent: string;
  retrieval_source: string;
  verification_mode: string;
  official_urls: { title: string; url: string }[];
  refused: boolean;
  citation_verified: boolean;
  citations: CitationItem[];
  latency_ms: number;
  disclaimer: string;
}

export interface AuthUser {
  id: string;
  full_name: string;
  email: string;
  role: "lawyer" | "admin";
  bar_council_id: string | null;
  state_bar_council: string | null;
  verification_status: "pending" | "approved" | "rejected";
  verified_badge: boolean;
  sanad_filename: string | null;
  phone?: string;
  designation?: string;
  years_experience?: number | null;
  specialization?: string;
  office_address?: string;
  bio?: string;
  avatar_url?: string | null;
  preferences?: Record<string, unknown>;
}

export interface MatterRecord {
  id: string;
  title: string;
  case_number: string | null;
  category: string;
  case_type: string;
  court_name: string;
  filing_date: string | null;
  next_hearing_date: string | null;
  source_channel: string;
  confidentiality: string;
  status: string;
  priority: string;
  summary: string;
  own_party: string;
  client_email: string;
  client_phone: string;
  opposition_party: string;
  strategy_notes: string;
  important_notes: string;
  compliance_summary: Record<string, unknown>;
  created_at: string | null;
  updated_at: string | null;
}

export interface CalendarEventRecord {
  id: string;
  matter_id: string | null;
  matter_title: string;
  title: string;
  event_type: string;
  event_date: string;
  end_date: string | null;
  court_or_location: string;
  meeting_link: string;
  description: string;
  reminder_minutes: number;
  is_urgent_deadline: boolean;
  hours_remaining: number;
  auto_drafted_email: string;
}

export interface ContactRecord {
  id: string;
  full_name: string;
  email: string;
  phone: string;
  address: string;
  organization: string;
  contact_type: string;
  associated_matter_ids: string[];
  associated_cases: { id: string; title: string }[];
  notes: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface HighlightSpan {
  id: string;
  start: number;
  end: number;
  color: "red" | "orange" | "yellow" | "blue" | "green";
  category: string;
  title: string;
  explanation: string;
  recommendation: string;
  text: string;
}

export interface LayoutBlock {
  block_id: string;
  kind: "heading" | "list_item" | "paragraph" | "page_break";
  text: string;
  start: number;
  end: number;
}

export interface AnalyzedDocumentResult {
  id: string | null;
  matter_id?: string | null;
  filename: string;
  file_format: string;
  original_text: string;
  structured_blocks: LayoutBlock[];
  highlights: HighlightSpan[];
  analysis: {
    summary: string;
    overall_risk: string;
    total_clauses: number;
    parties: string[];
    courts: string[];
    dates: string[];
    monetary_values: string[];
    legal_provisions: string[];
    obligations: string[];
    risks: { clause_id: string; severity: string; clause_type: string; title: string; explanation: string; excerpt: string }[];
    missing_or_ambiguous: string[];
    terminology: { term: string; explanation: string }[];
    recommendations: string[];
    highlight_counts: Record<string, number>;
    disclaimer: string;
  };
  created_at?: string | null;
}

function authHeaders(token: string | null): Record<string, string> {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function apiJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let msg = `API error ${res.status}`;
    try {
      const errBody = (await res.json()) as { detail?: string };
      if (errBody.detail) msg = errBody.detail;
    } catch {
      // ignore non-json error
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

// --- Auth & Profile ---
export async function signupLawyer(payload: {
  full_name: string;
  email: string;
  password: string;
  bar_council_id?: string;
  state_bar_council?: string;
  designation?: string;
  phone?: string;
  specialization?: string;
}): Promise<{ message: string; access_token: string; user: AuthUser }> {
  return apiJson(`${API_BASE}/auth/signup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function registerLawyer(formData: FormData): Promise<{ message: string; user: AuthUser }> {
  return apiJson(`${API_BASE}/auth/register`, { method: "POST", body: formData });
}

export async function loginUser(email: string, password: string): Promise<{ access_token: string; user: AuthUser }> {
  return apiJson(`${API_BASE}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
}

export async function logoutUser(token: string): Promise<void> {
  try {
    await apiJson(`${API_BASE}/auth/logout`, { method: "POST", headers: authHeaders(token) });
  } catch {
    // ignore network failures during logout
  }
}

export async function getMe(token: string): Promise<{ user: AuthUser }> {
  return apiJson(`${API_BASE}/auth/me`, { headers: authHeaders(token) });
}

export async function updateProfile(token: string, payload: Record<string, unknown>): Promise<{ user: AuthUser; message: string }> {
  return apiJson(`${API_BASE}/auth/profile`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
}

export async function changePassword(token: string, current_password: string, new_password: string): Promise<{ message: string }> {
  return apiJson(`${API_BASE}/auth/password`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ current_password, new_password }),
  });
}

export async function uploadAvatar(token: string, file: File): Promise<{ user: AuthUser; message: string }> {
  const fd = new FormData();
  fd.append("file", file);
  return apiJson(`${API_BASE}/auth/avatar`, {
    method: "POST",
    headers: authHeaders(token),
    body: fd,
  });
}

export interface FaqItem {
  q: string;
  a: string;
  category?: string;
  section?: string;
}

export async function getFaqs(): Promise<{ faqs: FaqItem[] }> {
  return apiJson(`${API_BASE}/auth/faqs`);
}

export async function submitSupport(token: string, subject: string, message: string): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/auth/support`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ subject, message }),
  });
}

export async function listLawyersAdmin(token: string, status?: string): Promise<{ lawyers: Record<string, unknown>[] }> {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiJson(`${API_BASE}/admin/lawyers${qs}`, { headers: authHeaders(token) });
}

export async function verifyLawyerAdmin(token: string, userId: string, decision: "approved" | "rejected"): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/admin/lawyers/${userId}/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ decision }),
  });
}

// --- Dashboard & Cases ---
export async function getDashboard(token: string): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/matters/dashboard`, { headers: authHeaders(token) });
}

export async function listMatters(
  token: string,
  params?: Record<string, string>
): Promise<{ matters: MatterRecord[] }> {
  const qs = params ? new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString() : "";
  return apiJson(`${API_BASE}/matters${qs ? `?${qs}` : ""}`, { headers: authHeaders(token) });
}

export async function createMatter(token: string, payload: Record<string, unknown>): Promise<{ matter: MatterRecord }> {
  return apiJson(`${API_BASE}/matters`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
}

export async function intakeMatter(
  token: string,
  payload: { channel: "whatsapp" | "email"; sender: string; subject: string; message_body: string }
): Promise<{ matter: MatterRecord }> {
  return apiJson(`${API_BASE}/matters/intake`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
}

export async function getMatterDetail(token: string, matterId: string): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/matters/${matterId}`, { headers: authHeaders(token) });
}

export async function updateMatter(token: string, matterId: string, payload: Record<string, unknown>): Promise<{ matter: MatterRecord }> {
  return apiJson(`${API_BASE}/matters/${matterId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
}

export async function deleteMatter(token: string, matterId: string): Promise<void> {
  await apiJson(`${API_BASE}/matters/${matterId}`, { method: "DELETE", headers: authHeaders(token) });
}

export async function addMatterTimeline(token: string, matterId: string, event_title: string, detail: string): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/matters/${matterId}/timeline`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ event_title, detail }),
  });
}

export async function uploadMatterDocument(token: string, matterId: string, formData: FormData): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/matters/${matterId}/documents`, {
    method: "POST",
    headers: authHeaders(token),
    body: formData,
  });
}

export async function deleteMatterDocument(token: string, matterId: string, docId: string): Promise<void> {
  await apiJson(`${API_BASE}/matters/${matterId}/documents/${docId}`, { method: "DELETE", headers: authHeaders(token) });
}

export async function scheduleMatterEvent(token: string, matterId: string, payload: Record<string, unknown>): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/matters/${matterId}/events`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
}

export async function addMatterTask(token: string, matterId: string, payload: Record<string, unknown>): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/matters/${matterId}/tasks`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
}

export async function toggleMatterTask(token: string, matterId: string, taskId: string, is_completed: boolean): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/matters/${matterId}/tasks/${taskId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ is_completed }),
  });
}

export async function deleteMatterTask(token: string, matterId: string, taskId: string): Promise<void> {
  await apiJson(`${API_BASE}/matters/${matterId}/tasks/${taskId}`, { method: "DELETE", headers: authHeaders(token) });
}

export async function runMatterCompliance(token: string, matterId: string, frameworks: string[]): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/matters/${matterId}/compliance`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ frameworks }),
  });
}

// --- AI Legal Assistant ---
export async function getChatSuggestions(): Promise<{ suggestions: string[] }> {
  return apiJson(`${API_BASE}/chat/suggestions`);
}

export async function listChatConversations(token: string): Promise<{ conversations: Record<string, unknown>[] }> {
  return apiJson(`${API_BASE}/chat/conversations`, { headers: authHeaders(token) });
}

export async function createChatConversation(token: string, title?: string): Promise<{ conversation: Record<string, unknown> }> {
  return apiJson(`${API_BASE}/chat/conversations`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ title: title || "New Legal Consultation" }),
  });
}

export async function getChatConversationDetail(token: string, convId: string): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/chat/conversations/${convId}`, { headers: authHeaders(token) });
}

export async function deleteChatConversation(token: string, convId: string): Promise<void> {
  await apiJson(`${API_BASE}/chat/conversations/${convId}`, { method: "DELETE", headers: authHeaders(token) });
}

export async function postChat(
  token: string | null,
  payload: {
    query: string;
    conversation_id?: string | null;
    doc_type?: "statute" | "judgment" | "scheme" | null;
    language?: "auto" | "en" | "hi" | "mr";
    history?: { role: string; content: string }[];
  }
): Promise<ChatResponse> {
  return apiJson<ChatResponse>(`${API_BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
}

export async function streamChat(
  token: string | null,
  payload: {
    query: string;
    conversation_id?: string | null;
    doc_type?: "statute" | "judgment" | "scheme" | null;
    language?: "auto" | "en" | "hi" | "mr";
    history?: { role: string; content: string }[];
  },
  callbacks: {
    onMeta?: (meta: Record<string, unknown>) => void;
    onDelta?: (text: string) => void;
    onDone?: (done: { answer: string; latency_ms: number }) => void;
  }
): Promise<void> {
  const res = await fetch(`${API_BASE}/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
  if (!res.ok || !res.body) {
    const fallback = await postChat(token, payload);
    callbacks.onMeta?.({
      conversation_id: fallback.conversation_id,
      detected_language: fallback.detected_language,
      intent: fallback.intent,
      retrieval_source: fallback.retrieval_source,
      verification_mode: fallback.verification_mode,
      citations: fallback.citations,
      official_urls: fallback.official_urls,
    });
    callbacks.onDone?.({ answer: fallback.answer, latency_ms: fallback.latency_ms });
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let currentEvent = "message";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split(/\r?\n/);
    buffer = lines.pop() ?? "";
    for (const rawLine of lines) {
      const line = rawLine.trimEnd();
      if (!line) {
        currentEvent = "message";
        continue;
      }
      if (line.startsWith("event:")) {
        currentEvent = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        const rawJson = line.slice(5).trim();
        if (!rawJson) continue;
        try {
          const parsed = JSON.parse(rawJson) as Record<string, unknown>;
          if (currentEvent === "meta") callbacks.onMeta?.(parsed);
          else if (currentEvent === "delta") callbacks.onDelta?.(String(parsed.text || ""));
          else if (currentEvent === "done") callbacks.onDone?.({ answer: String(parsed.answer || ""), latency_ms: Number(parsed.latency_ms || 0) });
        } catch {
          // ignore malformed SSE fragment
        }
      }
    }
  }
}

// --- Compliance Checker ---
export async function getComplianceCategories(): Promise<{ categories: string[] }> {
  return apiJson(`${API_BASE}/compliance/categories`);
}

export async function analyzeCompliance(token: string, formData: FormData): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/compliance/analyze`, {
    method: "POST",
    headers: authHeaders(token),
    body: formData,
  });
}

export async function listComplianceReports(token: string): Promise<{ reports: Record<string, unknown>[] }> {
  return apiJson(`${API_BASE}/compliance/reports`, { headers: authHeaders(token) });
}

export async function getComplianceReport(token: string, reportId: string): Promise<{ report: Record<string, unknown> }> {
  return apiJson(`${API_BASE}/compliance/reports/${reportId}`, { headers: authHeaders(token) });
}

export async function deleteComplianceReport(token: string, reportId: string): Promise<void> {
  await apiJson(`${API_BASE}/compliance/reports/${reportId}`, { method: "DELETE", headers: authHeaders(token) });
}

// --- Document Analyzer ---
export async function analyzeRichDocument(token: string, formData: FormData): Promise<AnalyzedDocumentResult> {
  return apiJson(`${API_BASE}/documents/analyze-rich`, {
    method: "POST",
    headers: authHeaders(token),
    body: formData,
  });
}

export async function listAnalyzedDocuments(token: string): Promise<{ documents: Record<string, unknown>[] }> {
  return apiJson(`${API_BASE}/documents/history`, { headers: authHeaders(token) });
}

export async function getAnalyzedDocument(token: string, docId: string): Promise<AnalyzedDocumentResult> {
  return apiJson(`${API_BASE}/documents/analyzed/${docId}`, { headers: authHeaders(token) });
}

export async function deleteAnalyzedDocument(token: string, docId: string): Promise<void> {
  await apiJson(`${API_BASE}/documents/analyzed/${docId}`, { method: "DELETE", headers: authHeaders(token) });
}

export async function downloadAnalyzedArtifact(
  token: string,
  docId: string,
  kind: "highlighted" | "report",
  format: "pdf" | "docx" | "html" | "md"
): Promise<Blob> {
  const res = await fetch(
    `${API_BASE}/documents/analyzed/${docId}/download?kind=${kind}&format=${format}`,
    { headers: authHeaders(token) }
  );
  if (!res.ok) throw new Error(`Download failed (${res.status})`);
  return res.blob();
}

export async function compareDocuments(doc_a: string, doc_b: string): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/documents/compare`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ doc_a, doc_b }),
  });
}

// --- Schedule & Calendar ---
export async function listCalendarEvents(token: string, eventType?: string): Promise<{ events: CalendarEventRecord[] }> {
  const qs = eventType && eventType !== "all" ? `?event_type=${encodeURIComponent(eventType)}` : "";
  return apiJson(`${API_BASE}/calendar/events${qs}`, { headers: authHeaders(token) });
}

export async function createCalendarEvent(token: string, payload: Record<string, unknown>): Promise<{ event: CalendarEventRecord }> {
  return apiJson(`${API_BASE}/calendar/events`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
}

export async function updateCalendarEvent(token: string, eventId: string, payload: Record<string, unknown>): Promise<{ event: CalendarEventRecord }> {
  return apiJson(`${API_BASE}/calendar/events/${eventId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
}

export async function deleteCalendarEvent(token: string, eventId: string): Promise<void> {
  await apiJson(`${API_BASE}/calendar/events/${eventId}`, { method: "DELETE", headers: authHeaders(token) });
}

// --- Contacts ---
export async function listContacts(token: string, q?: string, contact_type?: string): Promise<{ contacts: ContactRecord[] }> {
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (contact_type && contact_type !== "all") params.set("contact_type", contact_type);
  const qs = params.toString();
  return apiJson(`${API_BASE}/contacts${qs ? `?${qs}` : ""}`, { headers: authHeaders(token) });
}

export async function createContact(token: string, payload: Record<string, unknown>): Promise<{ contact: ContactRecord }> {
  return apiJson(`${API_BASE}/contacts`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
}

export async function updateContact(token: string, contactId: string, payload: Record<string, unknown>): Promise<{ contact: ContactRecord }> {
  return apiJson(`${API_BASE}/contacts/${contactId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
}

export async function deleteContact(token: string, contactId: string): Promise<void> {
  await apiJson(`${API_BASE}/contacts/${contactId}`, { method: "DELETE", headers: authHeaders(token) });
}

// --- Legacy compatibility helpers ---
export async function getCalendarAll(token: string): Promise<{ events: Record<string, unknown>[] }> {
  return apiJson(`${API_BASE}/matters/calendar/all`, { headers: authHeaders(token) });
}

export async function postDocumentAnalyze(payload: {
  document: string;
  mode: "contract" | "compliance" | "entities" | "contradictions";
  framework?: string;
}): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/documents/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function postMultiCompliance(payload: {
  document: string;
  frameworks: string[];
}): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/documents/compliance-multi`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function postRedline(document: string): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/documents/redline`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ document }),
  });
}

export async function downloadRedlinedDoc(payload: {
  title: string;
  document: string;
  manual_revisions: Record<string, string>;
  export_format: "pdf" | "docx";
}): Promise<Blob> {
  const res = await fetch(`${API_BASE}/documents/export`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`Export failed (${res.status})`);
  return res.blob();
}

export async function postSchemeEligibility(payload: {
  age: number;
  income: number;
  state: string;
  category: string;
  occupation: string;
  gender: string;
}): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/schemes/eligibility`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}
