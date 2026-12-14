"use client";

import { useEffect, useState } from "react";
import {
  addMatterTask,
  createMatter,
  getDashboard,
  getMatterDetail,
  intakeMatter,
  runMatterCompliance,
  scheduleMatterEvent,
  toggleMatterTask,
  updateMatter,
  uploadMatterDocument,
} from "../lib/api";

interface Props {
  token: string;
  initialMatterId?: string | null;
}

type CaseSubTab =
  | "overview"
  | "documents"
  | "schedules"
  | "timeline"
  | "tasks"
  | "parties"
  | "compliance"
  | "strategy";

export function MattersHub({ token, initialMatterId = null }: Props) {
  const [matters, setMatters] = useState<Record<string, unknown>[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(initialMatterId);
  const [detail, setDetail] = useState<Record<string, unknown> | null>(null);
  const [subTab, setSubTab] = useState<CaseSubTab>("overview");
  const [mode, setMode] = useState<"list" | "manual" | "intake">("list");
  const [error, setError] = useState<string | null>(null);

  // Manual creation
  const [newTitle, setNewTitle] = useState("");
  const [newOwn, setNewOwn] = useState("");
  const [newOpp, setNewOpp] = useState("");
  const [newSummary, setNewSummary] = useState("");

  // WhatsApp / Email intake
  const [channel, setChannel] = useState<"whatsapp" | "email">("whatsapp");
  const [sender, setSender] = useState("");
  const [subject, setSubject] = useState("");
  const [messageBody, setMessageBody] = useState("");

  // Single case updates
  const [docFile, setDocFile] = useState<File | null>(null);
  const [docText, setDocText] = useState("");
  const [evTitle, setEvTitle] = useState("");
  const [evType, setEvType] = useState("hearing");
  const [evDate, setEvDate] = useState("");
  const [evVenue, setEvVenue] = useState("");
  const [taskTitle, setTaskTitle] = useState("");
  const [taskNotes, setTaskNotes] = useState("");
  const [ownPartyEdit, setOwnPartyEdit] = useState("");
  const [oppPartyEdit, setOppPartyEdit] = useState("");
  const [strategyEdit, setStrategyEdit] = useState("");

  async function refreshList() {
    try {
      const res = await getDashboard(token);
      setMatters((res.matters as Record<string, unknown>[]) ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load matters");
    }
  }

  async function loadDetail(mid: string) {
    try {
      const d = await getMatterDetail(token, mid);
      setDetail(d);
      const m = (d.matter ?? {}) as Record<string, unknown>;
      setOwnPartyEdit(String(m.own_party ?? ""));
      setOppPartyEdit(String(m.opposition_party ?? ""));
      setStrategyEdit(String(m.strategy_notes ?? ""));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load case");
    }
  }

  useEffect(() => {
    void refreshList();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  useEffect(() => {
    if (selectedId) void loadDetail(selectedId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId]);

  async function handleManualCreate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const res = await createMatter(token, {
      title: newTitle,
      own_party: newOwn,
      opposition_party: newOpp,
      summary: newSummary,
    });
    const m = res.matter as unknown as Record<string, unknown>;
    setNewTitle("");
    setNewSummary("");
    setMode("list");
    await refreshList();
    setSelectedId(String(m.id));
  }

  async function handleIntake(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const res = await intakeMatter(token, {
      channel,
      sender,
      subject,
      message_body: messageBody,
    });
    const m = res.matter as unknown as Record<string, unknown>;
    setMessageBody("");
    setMode("list");
    await refreshList();
    setSelectedId(String(m.id));
  }

  async function handleUploadDoc(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedId) return;
    const fd = new FormData();
    if (docFile) fd.append("file", docFile);
    if (docText.trim()) fd.append("text_content", docText);
    fd.append("filename", docFile?.name || "pasted_case_doc.txt");
    await uploadMatterDocument(token, selectedId, fd);
    setDocFile(null);
    setDocText("");
    await loadDetail(selectedId);
  }

  async function handleScheduleEvent(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedId) return;
    await scheduleMatterEvent(token, selectedId, {
      title: evTitle,
      event_type: evType,
      event_date: evDate,
      court_or_location: evVenue,
    });
    setEvTitle("");
    setEvDate("");
    setEvVenue("");
    await loadDetail(selectedId);
  }

  async function handleAddTask(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedId) return;
    await addMatterTask(token, selectedId, { title: taskTitle, notes: taskNotes });
    setTaskTitle("");
    setTaskNotes("");
    await loadDetail(selectedId);
  }

  async function handleSaveMeta() {
    if (!selectedId) return;
    await updateMatter(token, selectedId, {
      own_party: ownPartyEdit,
      opposition_party: oppPartyEdit,
      strategy_notes: strategyEdit,
    });
    await loadDetail(selectedId);
  }

  async function handleRunCompliance() {
    if (!selectedId) return;
    await runMatterCompliance(token, selectedId, [
      "DPDP Act",
      "IT Act",
      "Consumer Protection Act",
      "Labour Laws",
    ]);
    await loadDetail(selectedId);
  }

  const mObj = (detail?.matter ?? {}) as Record<string, unknown>;
  const docs = (detail?.documents ?? []) as Record<string, unknown>[];
  const events = (detail?.events ?? []) as Record<string, unknown>[];
  const tasks = (detail?.tasks ?? []) as Record<string, unknown>[];
  const timeline = (detail?.timeline ?? []) as Record<string, unknown>[];

  return (
    <section style={{ display: "grid", gap: "1rem" }}>
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
        <button
          onClick={() => setMode("list")}
          style={{ padding: "0.45rem 0.9rem", borderRadius: 6, border: "1px solid var(--border)", background: mode === "list" ? "var(--accent)" : "var(--surface-alt)", color: mode === "list" ? "#fff" : "var(--text)", cursor: "pointer" }}
        >
          All Matters ({matters.length})
        </button>
        <button
          onClick={() => setMode("manual")}
          style={{ padding: "0.45rem 0.9rem", borderRadius: 6, border: "1px solid var(--border)", background: mode === "manual" ? "var(--accent)" : "var(--surface-alt)", color: mode === "manual" ? "#fff" : "var(--text)", cursor: "pointer" }}
        >
          + Add Manual Case
        </button>
        <button
          onClick={() => setMode("intake")}
          style={{ padding: "0.45rem 0.9rem", borderRadius: 6, border: "1px solid var(--border)", background: mode === "intake" ? "var(--accent)" : "var(--surface-alt)", color: mode === "intake" ? "#fff" : "var(--text)", cursor: "pointer" }}
        >
          ⚡ Auto-Intake (WhatsApp / Email MCP)
        </button>
      </div>

      {error && <p style={{ color: "var(--danger-text)" }}>{error}</p>}

      {mode === "manual" && (
        <form onSubmit={handleManualCreate} style={{ display: "grid", gap: "0.65rem", padding: "1rem", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface-alt)" }}>
          <input required placeholder="Case / Matter Title" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} />
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.5rem" }}>
            <input placeholder="Own Party (Client)" value={newOwn} onChange={(e) => setNewOwn(e.target.value)} />
            <input placeholder="Opposition Party" value={newOpp} onChange={(e) => setNewOpp(e.target.value)} />
          </div>
          <textarea rows={3} placeholder="Case summary..." value={newSummary} onChange={(e) => setNewSummary(e.target.value)} />
          <button type="submit" style={{ padding: "0.55rem 1rem", borderRadius: 6, border: "none", background: "var(--accent)", color: "#fff", fontWeight: 600, cursor: "pointer" }}>
            Create Matter
          </button>
        </form>
      )}

      {mode === "intake" && (
        <form onSubmit={handleIntake} style={{ display: "grid", gap: "0.65rem", padding: "1rem", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface-alt)" }}>
          <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
            <select value={channel} onChange={(e) => setChannel(e.target.value as "whatsapp" | "email")}>
              <option value="whatsapp">WhatsApp Intake</option>
              <option value="email">Email Intake</option>
            </select>
            <input required placeholder="Sender / Client Name" value={sender} onChange={(e) => setSender(e.target.value)} />
            <input placeholder="Subject / Topic" value={subject} onChange={(e) => setSubject(e.target.value)} />
          </div>
          <textarea
            rows={4}
            required
            placeholder="Paste client WhatsApp message or Email thread here to auto-extract parties, statutes, urgency, and create a Matter..."
            value={messageBody}
            onChange={(e) => setMessageBody(e.target.value)}
          />
          <button type="submit" style={{ padding: "0.55rem 1rem", borderRadius: 6, border: "none", background: "var(--accent)", color: "#fff", fontWeight: 600, cursor: "pointer" }}>
            Extract &amp; Create Intake Matter
          </button>
        </form>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "240px 1fr", gap: "1rem", alignItems: "start" }}>
        <div style={{ display: "grid", gap: "0.45rem" }}>
          {matters.map((m) => (
            <button
              key={String(m.id)}
              onClick={() => setSelectedId(String(m.id))}
              style={{
                textAlign: "left",
                padding: "0.65rem",
                borderRadius: 6,
                border: "1px solid var(--border)",
                background: selectedId === String(m.id) ? "var(--accent)" : "var(--surface-alt)",
                color: selectedId === String(m.id) ? "#fff" : "var(--text)",
                cursor: "pointer",
              }}
            >
              <div style={{ fontWeight: 600, fontSize: "0.88rem" }}>{String(m.title)}</div>
              <div style={{ fontSize: "0.75rem", opacity: 0.85 }}>{String(m.status)} | {String(m.priority)}</div>
            </button>
          ))}
        </div>

        {detail ? (
          <div style={{ padding: "1rem", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface)", display: "grid", gap: "0.9rem" }}>
            <div>
              <h3 style={{ margin: 0 }}>{String(mObj.title)}</h3>
              <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                Source: {String(mObj.source_channel)} | Confidentiality: {String(mObj.confidentiality)} | Status: {String(mObj.status)}
              </div>
            </div>

            <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
              {(
                [
                  ["overview", "Overview"],
                  ["documents", "Documents"],
                  ["schedules", "Schedules & Events"],
                  ["timeline", "Timeline"],
                  ["tasks", "Tasks & Notes"],
                  ["parties", "Parties"],
                  ["compliance", "Compliance"],
                  ["strategy", "Strategy Notes"],
                ] as const
              ).map(([k, label]) => (
                <button
                  key={k}
                  onClick={() => setSubTab(k)}
                  style={{
                    padding: "0.35rem 0.7rem",
                    borderRadius: 6,
                    border: "1px solid var(--border)",
                    background: subTab === k ? "var(--accent)" : "var(--surface-alt)",
                    color: subTab === k ? "#fff" : "var(--text)",
                    fontSize: "0.8rem",
                    cursor: "pointer",
                  }}
                >
                  {label}
                </button>
              ))}
            </div>

            {subTab === "overview" && (
              <p style={{ margin: 0, lineHeight: 1.55 }}>{String(mObj.summary || "No summary recorded.")}</p>
            )}

            {subTab === "documents" && (
              <div style={{ display: "grid", gap: "0.75rem" }}>
                <form onSubmit={handleUploadDoc} style={{ display: "grid", gap: "0.5rem" }}>
                  <input type="file" accept=".pdf,.txt,.md" onChange={(e) => setDocFile(e.target.files?.[0] ?? null)} />
                  <textarea rows={3} placeholder="Or paste document text..." value={docText} onChange={(e) => setDocText(e.target.value)} />
                  <button type="submit" style={{ padding: "0.45rem 0.9rem", borderRadius: 6, border: "none", background: "var(--accent)", color: "#fff", cursor: "pointer" }}>
                    Upload &amp; Analyze Case Document
                  </button>
                </form>
                {docs.map((d) => {
                  const an = (d.analysis ?? {}) as Record<string, unknown>;
                  return (
                    <div key={String(d.id)} style={{ padding: "0.65rem", borderRadius: 6, border: "1px solid var(--border)", background: "var(--surface-alt)", fontSize: "0.85rem" }}>
                      <strong>{String(d.filename)}</strong> — Clauses: {String(an.total_clauses ?? 0)}, Risk: <strong>{String(an.overall_risk ?? "n/a")}</strong>
                    </div>
                  );
                })}
              </div>
            )}

            {subTab === "schedules" && (
              <div style={{ display: "grid", gap: "0.75rem" }}>
                <form onSubmit={handleScheduleEvent} style={{ display: "grid", gap: "0.5rem" }}>
                  <input required placeholder="Event Title (e.g. Bail Hearing / WS Filing Deadline)" value={evTitle} onChange={(e) => setEvTitle(e.target.value)} />
                  <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                    <select value={evType} onChange={(e) => setEvType(e.target.value)}>
                      <option value="hearing">Court Hearing</option>
                      <option value="deadline">Filing Deadline</option>
                      <option value="client_meeting">Client Meeting</option>
                      <option value="filing">Filing</option>
                    </select>
                    <input type="date" required value={evDate} onChange={(e) => setEvDate(e.target.value)} />
                    <input placeholder="Court / Venue" value={evVenue} onChange={(e) => setEvVenue(e.target.value)} />
                  </div>
                  <button type="submit" style={{ padding: "0.45rem 0.9rem", borderRadius: 6, border: "none", background: "var(--accent)", color: "#fff", cursor: "pointer" }}>
                    Schedule Event (Auto-Drafts Reminder if &lt;72h)
                  </button>
                </form>
                {events.map((ev) => (
                  <div key={String(ev.id)} style={{ padding: "0.7rem", borderRadius: 6, border: "1px solid var(--border)", background: "var(--surface-alt)", fontSize: "0.85rem" }}>
                    <strong>{String(ev.title)}</strong> ({String(ev.event_type)}) — {String(ev.event_date)} at {String(ev.court_or_location || "TBD")}
                    {ev.auto_drafted_email ? (
                      <pre style={{ marginTop: "0.5rem", padding: "0.5rem", background: "var(--surface)", borderRadius: 6, whiteSpace: "pre-wrap", fontSize: "0.78rem" }}>
                        {String(ev.auto_drafted_email)}
                      </pre>
                    ) : null}
                  </div>
                ))}
              </div>
            )}

            {subTab === "timeline" && (
              <div style={{ display: "grid", gap: "0.5rem" }}>
                {timeline.map((tl) => (
                  <div key={String(tl.id)} style={{ padding: "0.55rem", borderLeft: "3px solid var(--accent)", background: "var(--surface-alt)", fontSize: "0.85rem" }}>
                    <strong>{String(tl.event_title)}</strong> — {String(tl.detail)}
                    <div style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>{String(tl.created_at)}</div>
                  </div>
                ))}
              </div>
            )}

            {subTab === "tasks" && (
              <div style={{ display: "grid", gap: "0.65rem" }}>
                <form onSubmit={handleAddTask} style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                  <input required placeholder="Task / Note title" value={taskTitle} onChange={(e) => setTaskTitle(e.target.value)} />
                  <input placeholder="Notes" value={taskNotes} onChange={(e) => setTaskNotes(e.target.value)} />
                  <button type="submit" style={{ padding: "0.45rem 0.9rem", borderRadius: 6, border: "none", background: "var(--accent)", color: "#fff", cursor: "pointer" }}>
                    Add Task
                  </button>
                </form>
                {tasks.map((t) => (
                  <label key={String(t.id)} style={{ display: "flex", gap: 8, alignItems: "center", fontSize: "0.88rem" }}>
                    <input
                      type="checkbox"
                      checked={Boolean(t.is_completed)}
                      onChange={async (e) => {
                        if (!selectedId) return;
                        await toggleMatterTask(token, selectedId, String(t.id), e.target.checked);
                        await loadDetail(selectedId);
                      }}
                    />
                    <span style={{ textDecoration: t.is_completed ? "line-through" : "none" }}>
                      <strong>{String(t.title)}</strong> {t.notes ? `— ${String(t.notes)}` : ""}
                    </span>
                  </label>
                ))}
              </div>
            )}

            {subTab === "parties" && (
              <div style={{ display: "grid", gap: "0.6rem" }}>
                <input placeholder="Own Party (Client)" value={ownPartyEdit} onChange={(e) => setOwnPartyEdit(e.target.value)} />
                <input placeholder="Opposition Party" value={oppPartyEdit} onChange={(e) => setOppPartyEdit(e.target.value)} />
                <button onClick={() => void handleSaveMeta()} style={{ padding: "0.45rem 0.9rem", borderRadius: 6, border: "none", background: "var(--accent)", color: "#fff", cursor: "pointer", width: "fit-content" }}>
                  Save Parties
                </button>
              </div>
            )}

            {subTab === "compliance" && (
              <div style={{ display: "grid", gap: "0.65rem" }}>
                <button onClick={() => void handleRunCompliance()} style={{ padding: "0.45rem 0.9rem", borderRadius: 6, border: "none", background: "var(--accent)", color: "#fff", cursor: "pointer", width: "fit-content" }}>
                  Run Multi-Sector Case Compliance Check
                </button>
                <pre style={{ background: "var(--surface-alt)", padding: "0.75rem", borderRadius: 6, overflowX: "auto", fontSize: "0.8rem" }}>
                  {JSON.stringify(mObj.compliance_summary ?? {}, null, 2)}
                </pre>
              </div>
            )}

            {subTab === "strategy" && (
              <div style={{ display: "grid", gap: "0.6rem" }}>
                <textarea rows={5} placeholder="Trial preparation & strategy notes..." value={strategyEdit} onChange={(e) => setStrategyEdit(e.target.value)} />
                <button onClick={() => void handleSaveMeta()} style={{ padding: "0.45rem 0.9rem", borderRadius: 6, border: "none", background: "var(--accent)", color: "#fff", cursor: "pointer", width: "fit-content" }}>
                  Save Strategy Notes
                </button>
              </div>
            )}
          </div>
        ) : (
          <p style={{ color: "var(--text-muted)" }}>Select a matter or create one to open the Single Case View Hub.</p>
        )}
      </div>
    </section>
  );
}
