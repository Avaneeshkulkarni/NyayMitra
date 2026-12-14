"use client";

import { useEffect, useState } from "react";
import {
  Briefcase,
  Edit3,
  FileText,
  Plus,
  Search,
  Trash2,
  Zap,
} from "lucide-react";
import {
  addMatterTask,
  addMatterTimeline,
  createMatter,
  deleteMatter,
  deleteMatterDocument,
  deleteMatterTask,
  getMatterDetail,
  intakeMatter,
  listMatters,
  runMatterCompliance,
  scheduleMatterEvent,
  toggleMatterTask,
  updateMatter,
  uploadMatterDocument,
  type MatterRecord,
} from "../lib/api";
import { ConfirmDialog, EmptyState, StatusBadge } from "./AppUI";

interface Props {
  token: string;
  initialMatterId?: string | null;
  onToast: (type: "success" | "error" | "info", message: string) => void;
}

const CATEGORIES = [
  "Civil",
  "Criminal",
  "Corporate",
  "Contract",
  "Consumer",
  "Labour",
  "Family",
  "Constitutional",
  "Arbitration",
  "Tax",
  "IPR",
];

type DetailTab = "overview" | "documents" | "events" | "tasks" | "history" | "compliance";

export function CasesView({ token, initialMatterId = null, onToast }: Props) {
  const [matters, setMatters] = useState<MatterRecord[]>([]);
  const [loadingList, setLoadingList] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(initialMatterId);
  const [detail, setDetail] = useState<Record<string, unknown> | null>(null);
  const [detailTab, setDetailTab] = useState<DetailTab>("overview");

  // Search, Filter, Sort
  const [searchQ, setSearchQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [priorityFilter, setPriorityFilter] = useState("all");
  const [sortBy, setSortBy] = useState<"updated_at" | "next_hearing_date" | "priority" | "title">("updated_at");

  // Modal state for Create/Edit/Intake
  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [intakeOpen, setIntakeOpen] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<MatterRecord | null>(null);

  // Case Form Fields
  const [fTitle, setFTitle] = useState("");
  const [fCaseNumber, setFCaseNumber] = useState("");
  const [fCategory, setFCategory] = useState("Civil");
  const [fCaseType, setFCaseType] = useState("Litigation");
  const [fCourt, setFCourt] = useState("");
  const [fFilingDate, setFFilingDate] = useState("");
  const [fNextHearing, setFNextHearing] = useState("");
  const [fStatus, setFStatus] = useState("active");
  const [fPriority, setFPriority] = useState("medium");
  const [fOwnParty, setFOwnParty] = useState("");
  const [fClientEmail, setFClientEmail] = useState("");
  const [fClientPhone, setFClientPhone] = useState("");
  const [fOppParty, setFOppParty] = useState("");
  const [fSummary, setFSummary] = useState("");
  const [fNotes, setFNotes] = useState("");

  // Intake Form
  const [inChannel, setInChannel] = useState<"whatsapp" | "email">("whatsapp");
  const [inSender, setInSender] = useState("");
  const [inSubject, setInSubject] = useState("");
  const [inBody, setInBody] = useState("");

  // Single Case Sub-actions
  const [docFile, setDocFile] = useState<File | null>(null);
  const [docText, setDocText] = useState("");
  const [evTitle, setEvTitle] = useState("");
  const [evType, setEvType] = useState("hearing");
  const [evDate, setEvDate] = useState("");
  const [evVenue, setEvVenue] = useState("");
  const [taskTitle, setTaskTitle] = useState("");
  const [taskNotes, setTaskNotes] = useState("");
  const [updateTitle, setUpdateTitle] = useState("");
  const [updateDetail, setUpdateDetail] = useState("");

  async function refreshList() {
    setLoadingList(true);
    try {
      const res = await listMatters(token, {
        q: searchQ,
        status: statusFilter,
        category: categoryFilter,
        priority: priorityFilter,
        sort_by: sortBy,
        sort_dir: sortBy === "title" || sortBy === "next_hearing_date" ? "asc" : "desc",
      });
      setMatters(res.matters);
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to load cases");
    } finally {
      setLoadingList(false);
    }
  }

  async function loadDetail(mid: string) {
    try {
      const d = await getMatterDetail(token, mid);
      setDetail(d);
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to load case details");
    }
  }

  useEffect(() => {
    void refreshList();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, statusFilter, categoryFilter, priorityFilter, sortBy]);

  useEffect(() => {
    if (initialMatterId) setSelectedId(initialMatterId);
  }, [initialMatterId]);

  useEffect(() => {
    if (selectedId) void loadDetail(selectedId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId]);

  function openNewModal() {
    setEditingId(null);
    setFTitle("");
    setFCaseNumber("");
    setFCategory("Civil");
    setFCaseType("Litigation");
    setFCourt("");
    setFFilingDate(new Date().toISOString().slice(0, 10));
    setFNextHearing("");
    setFStatus("active");
    setFPriority("medium");
    setFOwnParty("");
    setFClientEmail("");
    setFClientPhone("");
    setFOppParty("");
    setFSummary("");
    setFNotes("");
    setFormOpen(true);
  }

  function openEditModal(m: MatterRecord) {
    setEditingId(m.id);
    setFTitle(m.title);
    setFCaseNumber(m.case_number || "");
    setFCategory(m.category || "Civil");
    setFCaseType(m.case_type || "Litigation");
    setFCourt(m.court_name || "");
    setFFilingDate(m.filing_date || "");
    setFNextHearing(m.next_hearing_date || "");
    setFStatus(m.status);
    setFPriority(m.priority);
    setFOwnParty(m.own_party || "");
    setFClientEmail(m.client_email || "");
    setFClientPhone(m.client_phone || "");
    setFOppParty(m.opposition_party || "");
    setFSummary(m.summary || "");
    setFNotes(m.important_notes || "");
    setFormOpen(true);
  }

  async function handleSaveCase(e: React.FormEvent) {
    e.preventDefault();
    const payload = {
      title: fTitle,
      case_number: fCaseNumber || null,
      category: fCategory,
      case_type: fCaseType,
      court_name: fCourt,
      filing_date: fFilingDate || null,
      next_hearing_date: fNextHearing || null,
      status: fStatus,
      priority: fPriority,
      own_party: fOwnParty,
      client_email: fClientEmail,
      client_phone: fClientPhone,
      opposition_party: fOppParty,
      summary: fSummary,
      important_notes: fNotes,
    };
    try {
      if (editingId) {
        await updateMatter(token, editingId, payload);
        onToast("success", "Case updated.");
        if (selectedId === editingId) await loadDetail(editingId);
      } else {
        const res = await createMatter(token, payload);
        onToast("success", "Case created.");
        setSelectedId(res.matter.id);
      }
      setFormOpen(false);
      await refreshList();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to save case");
    }
  }

  async function handleIntake(e: React.FormEvent) {
    e.preventDefault();
    try {
      const res = await intakeMatter(token, {
        channel: inChannel,
        sender: inSender,
        subject: inSubject,
        message_body: inBody,
      });
      setIntakeOpen(false);
      setInSender("");
      setInSubject("");
      setInBody("");
      onToast("success", "Case created via MCP communication intake.");
      await refreshList();
      setSelectedId(res.matter.id);
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Intake failed");
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return;
    try {
      await deleteMatter(token, deleteTarget.id);
      onToast("success", "Case deleted.");
      if (selectedId === deleteTarget.id) {
        setSelectedId(null);
        setDetail(null);
      }
      setDeleteTarget(null);
      await refreshList();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Delete failed");
    }
  }

  const mObj = (detail?.matter ?? null) as MatterRecord | null;
  const docs = (detail?.documents ?? []) as Record<string, unknown>[];
  const events = (detail?.events ?? []) as Record<string, unknown>[];
  const tasks = (detail?.tasks ?? []) as Record<string, unknown>[];
  const timeline = (detail?.timeline ?? []) as Record<string, unknown>[];

  return (
    <div style={{ display: "grid", gap: "1rem" }}>
      {/* Top Toolbar */}
      <div className="nm-card" style={{ padding: "0.95rem 1.1rem", display: "grid", gap: "0.75rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flex: 1, minWidth: 220 }}>
            <Search size={16} color="var(--text-muted)" />
            <input
              type="text"
              placeholder="Search by title, case number, client, opposing party, or court..."
              value={searchQ}
              onChange={(e) => setSearchQ(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && void refreshList()}
              style={{ flex: 1 }}
            />
            <button type="button" className="nm-btn nm-btn-secondary" onClick={() => void refreshList()}>
              Search
            </button>
          </div>
          <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
            <button type="button" className="nm-btn nm-btn-secondary" onClick={() => setIntakeOpen(true)}>
              <Zap size={15} /> MCP Intake
            </button>
            <button type="button" className="nm-btn nm-btn-primary" onClick={openNewModal}>
              <Plus size={15} /> New Case
            </button>
          </div>
        </div>

        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="all">All Statuses</option>
            <option value="active">Active</option>
            <option value="intake">Intake</option>
            <option value="pending_review">Pending Review</option>
            <option value="completed">Completed</option>
            <option value="closed">Closed</option>
          </select>
          <select value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)}>
            <option value="all">All Categories</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
          <select value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value)}>
            <option value="all">All Priorities</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
          <select value={sortBy} onChange={(e) => setSortBy(e.target.value as typeof sortBy)}>
            <option value="updated_at">Sort: Recently Updated</option>
            <option value="next_hearing_date">Sort: Next Hearing Date</option>
            <option value="priority">Sort: Priority</option>
            <option value="title">Sort: Title (A–Z)</option>
          </select>
        </div>
      </div>

      {/* Main Split: Case List + Case Detail */}
      <div style={{ display: "grid", gridTemplateColumns: "minmax(270px, 340px) 1fr", gap: "1rem", alignItems: "start" }}>
        <div className="nm-card" style={{ padding: "0.75rem", display: "grid", gap: "0.5rem", maxHeight: "75vh", overflowY: "auto" }}>
          {loadingList ? (
            <p style={{ margin: "0.5rem", fontSize: "0.85rem", color: "var(--text-muted)" }}>Loading cases...</p>
          ) : matters.length === 0 ? (
            <div style={{ padding: "1.5rem 0.75rem", textAlign: "center", fontSize: "0.84rem", color: "var(--text-muted)" }}>
              No matching cases found. Click &ldquo;New Case&rdquo; to add one.
            </div>
          ) : (
            matters.map((m) => {
              const active = selectedId === m.id;
              return (
                <div
                  key={m.id}
                  onClick={() => setSelectedId(m.id)}
                  style={{
                    padding: "0.75rem",
                    borderRadius: 9,
                    border: `1px solid ${active ? "var(--accent)" : "var(--border)"}`,
                    background: active ? "var(--accent-soft)" : "var(--surface-alt)",
                    cursor: "pointer",
                    display: "grid",
                    gap: "0.35rem",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "0.4rem" }}>
                    <strong style={{ fontSize: "0.88rem", lineHeight: 1.3 }}>{m.title}</strong>
                    <StatusBadge status={m.priority} />
                  </div>
                  <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
                    {m.case_number || "No Case #"} · {m.category}
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 2 }}>
                    <StatusBadge status={m.status} />
                    <div style={{ display: "flex", gap: "0.35rem" }} onClick={(e) => e.stopPropagation()}>
                      <button
                        type="button"
                        className="nm-btn nm-btn-secondary"
                        style={{ padding: "0.2rem 0.45rem" }}
                        onClick={() => openEditModal(m)}
                        aria-label="Edit case"
                      >
                        <Edit3 size={13} />
                      </button>
                      <button
                        type="button"
                        className="nm-btn nm-btn-danger"
                        style={{ padding: "0.2rem 0.45rem" }}
                        onClick={() => setDeleteTarget(m)}
                        aria-label="Delete case"
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Single Case Detail */}
        {mObj ? (
          <div className="nm-card" style={{ padding: "1.25rem", display: "grid", gap: "1rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "0.75rem", borderBottom: "1px solid var(--border)", paddingBottom: "0.9rem" }}>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
                  <h2 style={{ margin: 0, fontSize: "1.18rem" }}>{mObj.title}</h2>
                  <StatusBadge status={mObj.status} />
                  <StatusBadge status={mObj.priority} />
                </div>
                <p style={{ margin: "0.3rem 0 0", fontSize: "0.82rem", color: "var(--text-muted)" }}>
                  Case #: <strong>{mObj.case_number || "Unassigned"}</strong> · {mObj.category} ({mObj.case_type})
                  {mObj.court_name ? ` · ${mObj.court_name}` : ""}
                </p>
              </div>
              <div style={{ display: "flex", gap: "0.45rem" }}>
                <button type="button" className="nm-btn nm-btn-secondary" onClick={() => openEditModal(mObj)}>
                  <Edit3 size={14} /> Edit Case
                </button>
                <button type="button" className="nm-btn nm-btn-danger" onClick={() => setDeleteTarget(mObj)}>
                  <Trash2 size={14} /> Delete
                </button>
              </div>
            </div>

            <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
              {(
                [
                  ["overview", "Overview & Notes"],
                  ["documents", `Documents (${docs.length})`],
                  ["events", `Hearings & Events (${events.length})`],
                  ["tasks", `Tasks (${tasks.length})`],
                  ["history", `Case History (${timeline.length})`],
                  ["compliance", "Compliance"],
                ] as const
              ).map(([k, label]) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => setDetailTab(k)}
                  className={`nm-btn ${detailTab === k ? "nm-btn-primary" : "nm-btn-secondary"}`}
                  style={{ padding: "0.38rem 0.75rem", fontSize: "0.8rem" }}
                >
                  {label}
                </button>
              ))}
            </div>

            {detailTab === "overview" && (
              <div style={{ display: "grid", gap: "0.95rem" }}>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: "0.75rem" }}>
                  <div style={{ padding: "0.75rem", borderRadius: 8, background: "var(--surface-alt)", border: "1px solid var(--border)" }}>
                    <div style={{ fontSize: "0.74rem", color: "var(--text-muted)" }}>Client / Own Party</div>
                    <div style={{ fontWeight: 600, marginTop: 2 }}>{mObj.own_party || "Not specified"}</div>
                    {(mObj.client_email || mObj.client_phone) && (
                      <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", marginTop: 3 }}>
                        {[mObj.client_email, mObj.client_phone].filter(Boolean).join(" · ")}
                      </div>
                    )}
                  </div>
                  <div style={{ padding: "0.75rem", borderRadius: 8, background: "var(--surface-alt)", border: "1px solid var(--border)" }}>
                    <div style={{ fontSize: "0.74rem", color: "var(--text-muted)" }}>Opposing Party</div>
                    <div style={{ fontWeight: 600, marginTop: 2 }}>{mObj.opposition_party || "Not specified"}</div>
                  </div>
                  <div style={{ padding: "0.75rem", borderRadius: 8, background: "var(--surface-alt)", border: "1px solid var(--border)" }}>
                    <div style={{ fontSize: "0.74rem", color: "var(--text-muted)" }}>Filing &amp; Next Hearing</div>
                    <div style={{ fontSize: "0.84rem", marginTop: 2 }}>
                      Filed: <strong>{mObj.filing_date || "N/A"}</strong>
                    </div>
                    <div style={{ fontSize: "0.84rem" }}>
                      Next Hearing: <strong>{mObj.next_hearing_date || "Not scheduled"}</strong>
                    </div>
                  </div>
                </div>

                <div>
                  <h4 style={{ margin: "0 0 0.35rem", fontSize: "0.88rem" }}>Case Description</h4>
                  <p style={{ margin: 0, fontSize: "0.88rem", lineHeight: 1.6, color: "var(--text-secondary)" }}>
                    {mObj.summary || "No case description recorded."}
                  </p>
                </div>

                <div>
                  <h4 style={{ margin: "0 0 0.35rem", fontSize: "0.88rem" }}>Important Notes &amp; Strategy</h4>
                  <p style={{ margin: 0, fontSize: "0.88rem", lineHeight: 1.6, color: "var(--text-secondary)", whiteSpace: "pre-wrap" }}>
                    {[mObj.important_notes, mObj.strategy_notes].filter(Boolean).join("\n\n") || "No notes recorded yet."}
                  </p>
                </div>
              </div>
            )}

            {detailTab === "documents" && (
              <div style={{ display: "grid", gap: "0.85rem" }}>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    const fd = new FormData();
                    if (docFile) fd.append("file", docFile);
                    if (docText.trim()) fd.append("text_content", docText);
                    fd.append("filename", docFile?.name || "case_document.txt");
                    try {
                      await uploadMatterDocument(token, mObj.id, fd);
                      setDocFile(null);
                      setDocText("");
                      onToast("success", "Document uploaded and analyzed.");
                      await loadDetail(mObj.id);
                    } catch (err) {
                      onToast("error", err instanceof Error ? err.message : "Upload failed");
                    }
                  }}
                  style={{ display: "grid", gap: "0.55rem", padding: "0.85rem", borderRadius: 8, background: "var(--surface-alt)", border: "1px solid var(--border)" }}
                >
                  <input type="file" accept=".pdf,.docx,.txt,.md" onChange={(e) => setDocFile(e.target.files?.[0] ?? null)} />
                  <textarea rows={3} placeholder="Or paste document text..." value={docText} onChange={(e) => setDocText(e.target.value)} />
                  <button type="submit" className="nm-btn nm-btn-primary" style={{ width: "fit-content" }}>
                    Upload &amp; Analyze Case Document
                  </button>
                </form>
                {docs.map((d) => {
                  const an = (d.analysis ?? {}) as Record<string, unknown>;
                  return (
                    <div
                      key={String(d.id)}
                      style={{
                        padding: "0.75rem",
                        borderRadius: 8,
                        border: "1px solid var(--border)",
                        background: "var(--surface-alt)",
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                      }}
                    >
                      <div style={{ display: "flex", alignItems: "center", gap: "0.55rem" }}>
                        <FileText size={16} color="var(--accent)" />
                        <div>
                          <div style={{ fontWeight: 600, fontSize: "0.86rem" }}>{String(d.filename)}</div>
                          <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
                            Clauses: {String(an.total_clauses ?? 0)} · Risk: {String(an.overall_risk ?? "n/a")}
                          </div>
                        </div>
                      </div>
                      <button
                        type="button"
                        className="nm-btn nm-btn-danger"
                        style={{ padding: "0.28rem 0.55rem" }}
                        onClick={async () => {
                          await deleteMatterDocument(token, mObj.id, String(d.id));
                          onToast("success", "Document removed.");
                          await loadDetail(mObj.id);
                        }}
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  );
                })}
              </div>
            )}

            {detailTab === "events" && (
              <div style={{ display: "grid", gap: "0.85rem" }}>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    try {
                      await scheduleMatterEvent(token, mObj.id, {
                        title: evTitle,
                        event_type: evType,
                        event_date: evDate,
                        court_or_location: evVenue,
                      });
                      setEvTitle("");
                      setEvDate("");
                      setEvVenue("");
                      onToast("success", "Event scheduled.");
                      await loadDetail(mObj.id);
                      await refreshList();
                    } catch (err) {
                      onToast("error", err instanceof Error ? err.message : "Failed to schedule event");
                    }
                  }}
                  style={{ display: "grid", gap: "0.55rem", padding: "0.85rem", borderRadius: 8, background: "var(--surface-alt)", border: "1px solid var(--border)" }}
                >
                  <input required placeholder="Hearing or deadline title" value={evTitle} onChange={(e) => setEvTitle(e.target.value)} />
                  <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                    <select value={evType} onChange={(e) => setEvType(e.target.value)}>
                      <option value="hearing">Court Hearing</option>
                      <option value="deadline">Filing Deadline</option>
                      <option value="client_meeting">Client Meeting</option>
                      <option value="consultation">Consultation</option>
                    </select>
                    <input type="datetime-local" required value={evDate} onChange={(e) => setEvDate(e.target.value)} />
                    <input placeholder="Court hall / Location" value={evVenue} onChange={(e) => setEvVenue(e.target.value)} />
                  </div>
                  <button type="submit" className="nm-btn nm-btn-primary" style={{ width: "fit-content" }}>
                    Schedule Event
                  </button>
                </form>
                {events.map((ev) => (
                  <div key={String(ev.id)} style={{ padding: "0.75rem", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface-alt)" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <strong style={{ fontSize: "0.86rem" }}>{String(ev.title)}</strong>
                      <StatusBadge status={String(ev.event_type)} />
                    </div>
                    <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", marginTop: 4 }}>
                      {new Date(String(ev.event_date)).toLocaleString()} · {String(ev.court_or_location || "Venue TBD")}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {detailTab === "tasks" && (
              <div style={{ display: "grid", gap: "0.75rem" }}>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    await addMatterTask(token, mObj.id, { title: taskTitle, notes: taskNotes });
                    setTaskTitle("");
                    setTaskNotes("");
                    await loadDetail(mObj.id);
                  }}
                  style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}
                >
                  <input required placeholder="Task title" value={taskTitle} onChange={(e) => setTaskTitle(e.target.value)} style={{ flex: 1, minWidth: 180 }} />
                  <input placeholder="Notes" value={taskNotes} onChange={(e) => setTaskNotes(e.target.value)} style={{ flex: 1, minWidth: 160 }} />
                  <button type="submit" className="nm-btn nm-btn-primary">Add Task</button>
                </form>
                {tasks.map((t) => (
                  <div
                    key={String(t.id)}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      padding: "0.6rem 0.75rem",
                      borderRadius: 8,
                      border: "1px solid var(--border)",
                      background: "var(--surface-alt)",
                    }}
                  >
                    <label style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer", fontSize: "0.86rem" }}>
                      <input
                        type="checkbox"
                        checked={Boolean(t.is_completed)}
                        onChange={async (e) => {
                          await toggleMatterTask(token, mObj.id, String(t.id), e.target.checked);
                          await loadDetail(mObj.id);
                        }}
                      />
                      <span style={{ textDecoration: t.is_completed ? "line-through" : "none" }}>
                        <strong>{String(t.title)}</strong> {t.notes ? `— ${String(t.notes)}` : ""}
                      </span>
                    </label>
                    <button
                      type="button"
                      className="nm-btn nm-btn-danger"
                      style={{ padding: "0.22rem 0.45rem" }}
                      onClick={async () => {
                        await deleteMatterTask(token, mObj.id, String(t.id));
                        await loadDetail(mObj.id);
                      }}
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                ))}
              </div>
            )}

            {detailTab === "history" && (
              <div style={{ display: "grid", gap: "0.75rem" }}>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    await addMatterTimeline(token, mObj.id, updateTitle, updateDetail);
                    setUpdateTitle("");
                    setUpdateDetail("");
                    onToast("success", "Case update logged.");
                    await loadDetail(mObj.id);
                  }}
                  style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}
                >
                  <input required placeholder="Update title (e.g., Written Statement Filed)" value={updateTitle} onChange={(e) => setUpdateTitle(e.target.value)} style={{ flex: 1, minWidth: 180 }} />
                  <input placeholder="Details / Order summary" value={updateDetail} onChange={(e) => setUpdateDetail(e.target.value)} style={{ flex: 1, minWidth: 180 }} />
                  <button type="submit" className="nm-btn nm-btn-primary">Log Update</button>
                </form>
                {timeline.map((tl) => (
                  <div key={String(tl.id)} style={{ padding: "0.65rem 0.8rem", borderLeft: "3px solid var(--accent)", background: "var(--surface-alt)", borderRadius: "0 8px 8px 0" }}>
                    <div style={{ fontWeight: 600, fontSize: "0.86rem" }}>{String(tl.event_title)}</div>
                    <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)", marginTop: 2 }}>{String(tl.detail)}</div>
                    <div style={{ fontSize: "0.72rem", color: "var(--text-muted)", marginTop: 3 }}>
                      {tl.created_at ? new Date(String(tl.created_at)).toLocaleString() : ""}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {detailTab === "compliance" && (
              <div style={{ display: "grid", gap: "0.75rem" }}>
                <button
                  type="button"
                  className="nm-btn nm-btn-primary"
                  style={{ width: "fit-content" }}
                  onClick={async () => {
                    await runMatterCompliance(token, mObj.id, ["DPDP Act", "IT Act", "Consumer Protection Act", "Labour Laws"]);
                    onToast("success", "Case compliance audit completed.");
                    await loadDetail(mObj.id);
                  }}
                >
                  Run Case Compliance Audit
                </button>
                <pre style={{ margin: 0, padding: "0.85rem", borderRadius: 8, background: "var(--surface-alt)", border: "1px solid var(--border)", overflowX: "auto", fontSize: "0.8rem" }}>
                  {JSON.stringify(mObj.compliance_summary ?? {}, null, 2)}
                </pre>
              </div>
            )}
          </div>
        ) : (
          <EmptyState
            icon={<Briefcase size={22} />}
            title="Select a case to view details"
            description="Choose a case from the list or create a new legal matter to manage documents, hearings, tasks, and updates."
            action={
              <button type="button" className="nm-btn nm-btn-primary" onClick={openNewModal}>
                <Plus size={15} /> Create First Case
              </button>
            }
          />
        )}
      </div>

      {/* Create / Edit Case Modal */}
      {formOpen && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(9,13,22,0.55)", display: "flex", alignItems: "center", justifyContent: "center", padding: "1rem", zIndex: 60 }}>
          <form onSubmit={handleSaveCase} className="nm-card" style={{ width: "100%", maxWidth: 680, maxHeight: "90vh", overflowY: "auto", padding: "1.35rem", display: "grid", gap: "0.75rem", boxShadow: "var(--shadow-lg)" }}>
            <h3 style={{ margin: 0 }}>{editingId ? "Edit Legal Case" : "Create New Legal Case"}</h3>
            <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: "0.65rem" }}>
              <input required placeholder="Case Title (e.g., Sharma v. Acme India)" value={fTitle} onChange={(e) => setFTitle(e.target.value)} />
              <input placeholder="Case Number (auto if blank)" value={fCaseNumber} onChange={(e) => setFCaseNumber(e.target.value)} />
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: "0.6rem" }}>
              <select value={fCategory} onChange={(e) => setFCategory(e.target.value)}>
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
              <select value={fCaseType} onChange={(e) => setFCaseType(e.target.value)}>
                <option value="Litigation">Litigation</option>
                <option value="Advisory">Advisory</option>
                <option value="Arbitration">Arbitration</option>
                <option value="Writ Petition">Writ Petition</option>
                <option value="Contract Review">Contract Review</option>
                <option value="Compliance">Compliance</option>
              </select>
              <select value={fStatus} onChange={(e) => setFStatus(e.target.value)}>
                <option value="active">Active</option>
                <option value="intake">Intake</option>
                <option value="pending_review">Pending Review</option>
                <option value="completed">Completed</option>
                <option value="closed">Closed</option>
              </select>
              <select value={fPriority} onChange={(e) => setFPriority(e.target.value)}>
                <option value="high">High Priority</option>
                <option value="medium">Medium Priority</option>
                <option value="low">Low Priority</option>
              </select>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "0.6rem" }}>
              <input placeholder="Court / Forum Name" value={fCourt} onChange={(e) => setFCourt(e.target.value)} />
              <label style={{ display: "grid", gap: 3, fontSize: "0.76rem", color: "var(--text-muted)" }}>
                Filing Date
                <input type="date" value={fFilingDate} onChange={(e) => setFFilingDate(e.target.value)} />
              </label>
              <label style={{ display: "grid", gap: 3, fontSize: "0.76rem", color: "var(--text-muted)" }}>
                Next Hearing Date
                <input type="date" value={fNextHearing} onChange={(e) => setFNextHearing(e.target.value)} />
              </label>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.6rem" }}>
              <input placeholder="Client / Own Party Name" value={fOwnParty} onChange={(e) => setFOwnParty(e.target.value)} />
              <input placeholder="Opposing Party Name" value={fOppParty} onChange={(e) => setFOppParty(e.target.value)} />
              <input type="email" placeholder="Client Email" value={fClientEmail} onChange={(e) => setFClientEmail(e.target.value)} />
              <input placeholder="Client Phone" value={fClientPhone} onChange={(e) => setFClientPhone(e.target.value)} />
            </div>
            <textarea rows={3} placeholder="Case description / facts summary..." value={fSummary} onChange={(e) => setFSummary(e.target.value)} />
            <textarea rows={2} placeholder="Important notes & strategy..." value={fNotes} onChange={(e) => setFNotes(e.target.value)} />
            <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.55rem" }}>
              <button type="button" className="nm-btn nm-btn-secondary" onClick={() => setFormOpen(false)}>Cancel</button>
              <button type="submit" className="nm-btn nm-btn-primary">{editingId ? "Save Changes" : "Create Case"}</button>
            </div>
          </form>
        </div>
      )}

      {/* MCP Intake Modal */}
      {intakeOpen && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(9,13,22,0.55)", display: "flex", alignItems: "center", justifyContent: "center", padding: "1rem", zIndex: 60 }}>
          <form onSubmit={handleIntake} className="nm-card" style={{ width: "100%", maxWidth: 540, padding: "1.35rem", display: "grid", gap: "0.75rem", boxShadow: "var(--shadow-lg)" }}>
            <h3 style={{ margin: 0 }}>MCP Communication Intake (WhatsApp / Email)</h3>
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <select value={inChannel} onChange={(e) => setInChannel(e.target.value as "whatsapp" | "email")}>
                <option value="whatsapp">WhatsApp</option>
                <option value="email">Email</option>
              </select>
              <input required placeholder="Client / Sender Name" value={inSender} onChange={(e) => setInSender(e.target.value)} style={{ flex: 1 }} />
            </div>
            <input placeholder="Subject / Topic" value={inSubject} onChange={(e) => setInSubject(e.target.value)} />
            <textarea required rows={4} placeholder="Paste message thread to auto-extract parties, urgency, and open a case..." value={inBody} onChange={(e) => setInBody(e.target.value)} />
            <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.55rem" }}>
              <button type="button" className="nm-btn nm-btn-secondary" onClick={() => setIntakeOpen(false)}>Cancel</button>
              <button type="submit" className="nm-btn nm-btn-primary">Extract &amp; Create Case</button>
            </div>
          </form>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Legal Case"
        message={`Are you sure you want to permanently delete "${deleteTarget?.title || ""}" and its attached documents, tasks, and events?`}
        confirmLabel="Delete Case"
        onConfirm={() => void confirmDelete()}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
