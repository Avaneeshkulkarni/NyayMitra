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
}

export interface ChatResponse {
  answer: string;
  detected_language: string;
  intent: string;
  retrieval_source: string;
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

export async function postChat(payload: {
  query: string;
  doc_type?: "statute" | "judgment" | "scheme" | null;
  language?: "auto" | "en" | "hi" | "mr";
}): Promise<ChatResponse> {
  return apiJson<ChatResponse>(`${API_BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function postDocumentAnalyze(payload: {
  document: string;
  mode: "contract" | "compliance" | "entities" | "contradictions";
  framework?: string;
}): Promise<Record<string, unknown>> {
  return apiJson<Record<string, unknown>>(`${API_BASE}/documents/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function postMultiCompliance(payload: {
  document: string;
  frameworks: string[];
}): Promise<Record<string, unknown>> {
  return apiJson<Record<string, unknown>>(`${API_BASE}/documents/compliance-multi`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function postRedline(document: string): Promise<Record<string, unknown>> {
  return apiJson<Record<string, unknown>>(`${API_BASE}/documents/redline`, {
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
  return apiJson<Record<string, unknown>>(`${API_BASE}/schemes/eligibility`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function registerLawyer(formData: FormData): Promise<{ message: string; user: AuthUser }> {
  return apiJson<{ message: string; user: AuthUser }>(`${API_BASE}/auth/register`, {
    method: "POST",
    body: formData,
  });
}

export async function loginUser(email: string, password: string): Promise<{ access_token: string; user: AuthUser }> {
  return apiJson<{ access_token: string; user: AuthUser }>(`${API_BASE}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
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

export async function getDashboard(token: string): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/matters/dashboard`, { headers: authHeaders(token) });
}

export async function createMatter(token: string, payload: Record<string, unknown>): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/matters`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
}

export async function intakeMatter(token: string, payload: { channel: "whatsapp" | "email"; sender: string; subject: string; message_body: string }): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/matters/intake`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
}

export async function getMatterDetail(token: string, matterId: string): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/matters/${matterId}`, { headers: authHeaders(token) });
}

export async function updateMatter(token: string, matterId: string, payload: Record<string, unknown>): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/matters/${matterId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
}

export async function uploadMatterDocument(token: string, matterId: string, formData: FormData): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/matters/${matterId}/documents`, {
    method: "POST",
    headers: authHeaders(token),
    body: formData,
  });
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

export async function runMatterCompliance(token: string, matterId: string, frameworks: string[]): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/matters/${matterId}/compliance`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ frameworks }),
  });
}

export async function getCalendarAll(token: string): Promise<{ events: Record<string, unknown>[] }> {
  return apiJson(`${API_BASE}/matters/calendar/all`, { headers: authHeaders(token) });
}

export async function updateProfile(token: string, payload: Record<string, unknown>): Promise<{ user: AuthUser }> {
  return apiJson(`${API_BASE}/auth/profile`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
}

export async function getFaqs(): Promise<{ faqs: { q: string; a: string }[] }> {
  return apiJson(`${API_BASE}/auth/faqs`);
}

export async function submitSupport(token: string, subject: string, message: string): Promise<Record<string, unknown>> {
  return apiJson(`${API_BASE}/auth/support`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ subject, message }),
  });
}
