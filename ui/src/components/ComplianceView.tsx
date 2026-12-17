"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  Download,
  FileText,
  FileUp,
  HelpCircle,
  Plus,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import {
  analyzeCompliance,
  deleteComplianceReport,
  getComplianceCategories,
  getComplianceReport,
  listComplianceReports,
  listMatters,
  type MatterRecord,
} from "../lib/api";
import { ConfirmDialog, EmptyState, StatusBadge } from "./AppUI";

const FRAMEWORKS = [
  { id: "DPDP Act", label: "DPDP Act, 2023", hint: "Notice, consent, breach & erasure" },
  { id: "IT Act", label: "IT Act, 2000", hint: "Cybersecurity & intermediary rules" },
  { id: "Consumer Protection Act", label: "Consumer Protection Act", hint: "Refunds, disclosures & forum rights" },
  { id: "Labour Laws", label: "Labour & POSH Laws", hint: "Non-compete, termination & POSH" },
];

const BUCKET_META = [
  {
    key: "Non-Compliant",
    desc: "Direct statutory conflicts or prohibited terms",
    border: "var(--danger-border)",
    bg: "var(--danger-bg)",
    text: "var(--danger-text)",
  },
  {
    key: "Partially Compliant",
    desc: "Missing clauses or incomplete safeguards",
    border: "var(--warn-border)",
    bg: "var(--warn-bg)",
    text: "var(--warn-text)",
  },
  {
    key: "Requires Further Review",
    desc: "Needs counsel verification or context",
    border: "var(--info-border)",
    bg: "var(--info-bg)",
    text: "var(--info-text)",
  },
  {
    key: "Compliant",
    desc: "Satisfies checked statutory checkpoints",
    border: "var(--ok-border)",
    bg: "var(--ok-bg)",
    text: "var(--ok-text)",
  },
] as const;

const SAMPLE_POLICY_TEXT = `PRIVACY & EMPLOYMENT TERMS
1. Data Collection & Consent: By using our platform, User grants irrevocable consent to collect and process personal data and waives consent withdrawal rights.
2. Security: Company takes no responsibility and disclaims all liability for any personal data breach.
3. Post-Exit Restriction: Employee agrees not to work for any competing business in India for 2 years after termination of employment.
4. Consumer Terms: No refund under any circumstances; customer agrees to waive consumer forum access.`;

interface Props {
  token: string;
  onToast: (type: "success" | "error" | "info", message: string) => void;
}

export function ComplianceView({ token, onToast }: Props) {
  const [categories, setCategories] = useState<string[]>([
    "Data Privacy & DPDP Act 2023",
    "Cybersecurity & IT Act 2000",
    "Consumer Protection Act 2019",
    "Employment, Labour & POSH Laws",
    "Corporate & Commercial Contracts",
  ]);
  const [matters, setMatters] = useState<MatterRecord[]>([]);
  const [category, setCategory] = useState("Data Privacy & DPDP Act 2023");
  const [selectedFw, setSelectedFw] = useState<string[]>(["DPDP Act", "IT Act", "Labour Laws"]);
  const [title, setTitle] = useState("");
  const [matterId, setMatterId] = useState("");
  const [businessContext, setBusinessContext] = useState("");
  const [docText, setDocText] = useState("");
  const [docFile, setDocFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [saveReport, setSaveReport] = useState(true);
  const [loading, setLoading] = useState(false);
  const [showForm, setShowForm] = useState(true);

  const [reports, setReports] = useState<Record<string, unknown>[]>([]);
  const [historySearch, setHistorySearch] = useState("");
  const [activeReport, setActiveReport] = useState<Record<string, unknown> | null>(null);
  const [activeBucket, setActiveBucket] = useState<string>("all");
  const [findingSearch, setFindingSearch] = useState("");
  const [copiedSummary, setCopiedSummary] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<{ id: string; title: string } | null>(null);

  async function refreshReports() {
    try {
      const res = await listComplianceReports(token);
      setReports(res.reports);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    void refreshReports();
    void (async () => {
      try {
        const [catRes, matRes] = await Promise.all([
          getComplianceCategories(),
          listMatters(token),
        ]);
        if (catRes.categories.length > 0) setCategories(catRes.categories);
        setMatters(matRes.matters);
      } catch {
        // ignore
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  function toggleFw(fw: string) {
    setSelectedFw((prev) => (prev.includes(fw) ? prev.filter((f) => f !== fw) : [...prev, fw]));
  }

  function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) setDocFile(file);
  }

  function loadSample() {
    setTitle("Sample Privacy & Employment Audit");
    setCategory("Data Privacy & DPDP Act 2023");
    setSelectedFw(["DPDP Act", "IT Act", "Consumer Protection Act", "Labour Laws"]);
    setBusinessContext(
      "Indian B2B/B2C SaaS platform onboarding employees and processing customer personal data."
    );
    setDocText(SAMPLE_POLICY_TEXT);
    setDocFile(null);
    onToast("info", "Sample policy loaded. Click Run Compliance Assessment.");
  }

  async function handleRun(e: React.FormEvent) {
    e.preventDefault();
    if (selectedFw.length === 0) {
      onToast("error", "Select at least one statutory framework.");
      return;
    }
    setLoading(true);
    try {
      const fd = new FormData();
      fd.append("category", category);
      fd.append("title", title);
      fd.append("frameworks", JSON.stringify(selectedFw));
      fd.append("business_context", businessContext);
      fd.append("document_text", docText);
      fd.append("save_report", String(saveReport));
      if (matterId) fd.append("matter_id", matterId);
      if (docFile) fd.append("file", docFile);

      const res = await analyzeCompliance(token, fd);
      setActiveReport(res);
      setActiveBucket("all");
      setFindingSearch("");
      setShowForm(false);
      onToast(
        "success",
        saveReport ? "Compliance assessment complete and saved." : "Compliance assessment complete."
      );
      if (saveReport) await refreshReports();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Compliance check failed");
    } finally {
      setLoading(false);
    }
  }

  async function openSavedReport(rid: string) {
    try {
      const res = await getComplianceReport(token, rid);
      setActiveReport(res.report);
      setActiveBucket("all");
      setFindingSearch("");
      setShowForm(false);
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to load report");
    }
  }

  async function confirmDeleteReport() {
    if (!deleteTarget) return;
    try {
      await deleteComplianceReport(token, deleteTarget.id);
      if (
        String(activeReport?.report_id || activeReport?.id || "") === deleteTarget.id
      ) {
        setActiveReport(null);
        setShowForm(true);
      }
      setDeleteTarget(null);
      await refreshReports();
      onToast("success", "Compliance report deleted.");
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to delete report");
    }
  }

  function exportReportMarkdown() {
    if (!activeReport) return;
    const rows = (activeReport.findings ?? []) as Record<string, unknown>[];
    const lines = [
      `# ${String(activeReport.title || activeReport.category)}`,
      `> ${String(activeReport.disclaimer || "")}`,
      "",
      `**Category:** ${String(activeReport.category || "")}`,
      `**Overall Status:** ${String(activeReport.overall_status || "")}`,
      `**Frameworks:** ${((activeReport.frameworks as string[]) || []).join(", ")}`,
      "",
      "## Executive Summary",
      String(activeReport.summary || ""),
      "",
      "## Findings",
      ...rows.map(
        (f) =>
          `### [${String(f.status)}] ${String(f.title)} (${String(f.risk_level || "Medium")} Risk)\n` +
          `- **Legal Reference:** ${String(f.legal_reference || "N/A")}\n` +
          `- **Explanation:** ${String(f.explanation || "")}\n` +
          `- **Corrective Action:** ${String(f.corrective_action || "Review with counsel")}\n`
      ),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "compliance_report.md";
    a.click();
    URL.revokeObjectURL(url);
  }

  async function copySummaryText() {
    if (!activeReport) return;
    try {
      await navigator.clipboard.writeText(
        `${String(activeReport.title || activeReport.category)} (${String(activeReport.overall_status)})\n\n${String(activeReport.summary || "")}`
      );
      setCopiedSummary(true);
      setTimeout(() => setCopiedSummary(false), 1600);
    } catch {
      onToast("error", "Clipboard unavailable");
    }
  }

  const findings = (activeReport?.findings ?? []) as Record<string, unknown>[];
  const counts = (activeReport?.counts ?? {}) as Record<string, number>;
  const filteredFindings = findings.filter((f) => {
    if (activeBucket !== "all" && String(f.status) !== activeBucket) return false;
    if (findingSearch.trim()) {
      const q = findingSearch.toLowerCase();
      const hay = `${f.title || ""} ${f.legal_reference || ""} ${f.explanation || ""} ${f.corrective_action || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const filteredReports = reports.filter((r) =>
    historySearch.trim()
      ? String(r.title || "").toLowerCase().includes(historySearch.toLowerCase()) ||
        String(r.category || "").toLowerCase().includes(historySearch.toLowerCase())
      : true
  );

  const totalFindings = Math.max(1, findings.length);
  const compliantPct = Math.round(((counts["Compliant"] ?? 0) / totalFindings) * 100);
  const activeReportId = String(activeReport?.report_id || activeReport?.id || "");

  return (
    <div style={{ display: "grid", gridTemplateColumns: "minmax(230px, 280px) 1fr", gap: "1rem", alignItems: "start" }}>
      {/* Saved Reports Sidebar */}
      <aside className="nm-card" style={{ padding: "0.9rem", display: "grid", gap: "0.7rem", maxHeight: "82vh", overflowY: "auto" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <span style={{ fontSize: "0.76rem", fontWeight: 700, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.04em" }}>
            Saved Reports ({reports.length})
          </span>
          <button
            type="button"
            className="nm-btn nm-btn-primary"
            style={{ padding: "0.3rem 0.6rem", fontSize: "0.76rem" }}
            onClick={() => setShowForm(true)}
          >
            <Plus size={13} /> New Check
          </button>
        </div>

        {reports.length > 0 && (
          <div style={{ position: "relative" }}>
            <input
              placeholder="Filter reports..."
              value={historySearch}
              onChange={(e) => setHistorySearch(e.target.value)}
              style={{ width: "100%", paddingLeft: "1.9rem", fontSize: "0.8rem" }}
            />
            <Search size={13} color="var(--text-muted)" style={{ position: "absolute", left: 10, top: "50%", transform: "translateY(-50%)" }} />
          </div>
        )}

        {filteredReports.length === 0 ? (
          <p style={{ margin: 0, fontSize: "0.82rem", color: "var(--text-muted)", lineHeight: 1.45 }}>
            {reports.length === 0
              ? "Run an audit with Save Report enabled to build your compliance archive."
              : "No reports match your filter."}
          </p>
        ) : (
          <div style={{ display: "grid", gap: "0.45rem" }}>
            {filteredReports.map((r) => {
              const rid = String(r.id);
              const isSelected = activeReportId === rid;
              return (
                <div
                  key={rid}
                  onClick={() => void openSavedReport(rid)}
                  style={{
                    padding: "0.65rem 0.7rem",
                    borderRadius: 9,
                    border: `1px solid ${isSelected ? "var(--accent)" : "var(--border)"}`,
                    background: isSelected ? "var(--accent-soft)" : "var(--surface-alt)",
                    cursor: "pointer",
                    display: "grid",
                    gap: "0.35rem",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 6 }}>
                    <strong style={{ fontSize: "0.82rem", lineHeight: 1.3 }}>{String(r.title)}</strong>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setDeleteTarget({ id: rid, title: String(r.title) });
                      }}
                      style={{ background: "none", border: "none", color: "var(--text-muted)", cursor: "pointer", padding: 2 }}
                      aria-label="Delete report"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 4 }}>
                    <StatusBadge status={String(r.overall_status)} />
                    <span style={{ fontSize: "0.7rem", color: "var(--text-muted)" }}>
                      {r.created_at ? new Date(String(r.created_at)).toLocaleDateString() : ""}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </aside>

      {/* Main Compliance Workbench */}
      <div style={{ display: "grid", gap: "1rem" }}>
        {/* Compact Header Toggle when form collapsed */}
        {!showForm && activeReport && (
          <div className="nm-card" style={{ padding: "0.8rem 1.1rem", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.86rem", color: "var(--text-secondary)" }}>
              <ShieldCheck size={17} color="var(--accent)" />
              <span>Viewing saved/recent compliance assessment</span>
            </div>
            <button type="button" className="nm-btn nm-btn-primary" onClick={() => setShowForm(true)}>
              <Plus size={14} /> Run New Compliance Check
            </button>
          </div>
        )}

        {showForm && (
          <form onSubmit={handleRun} className="nm-card" style={{ padding: "1.25rem", display: "grid", gap: "1rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.6rem" }}>
              <div>
                <h2 style={{ margin: 0, fontSize: "1.08rem", display: "flex", alignItems: "center", gap: "0.45rem" }}>
                  <ShieldCheck size={19} color="var(--accent)" /> AI Legal Compliance Checker
                </h2>
                <p style={{ margin: "0.2rem 0 0", fontSize: "0.82rem", color: "var(--text-muted)" }}>
                  Audit business practices, policies, and contracts against Indian statutory frameworks.
                </p>
              </div>
              <div style={{ display: "flex", gap: "0.45rem" }}>
                <button type="button" className="nm-btn nm-btn-secondary" onClick={loadSample}>
                  <Sparkles size={14} /> Try Sample Policy
                </button>
                {activeReport && (
                  <button type="button" className="nm-btn nm-btn-secondary" onClick={() => setShowForm(false)}>
                    View Current Results
                  </button>
                )}
              </div>
            </div>

            {/* Step 1: Scope */}
            <div style={{ display: "grid", gap: "0.75rem", padding: "0.95rem", borderRadius: 10, background: "var(--surface-alt)", border: "1px solid var(--border)" }}>
              <div style={{ fontSize: "0.76rem", fontWeight: 700, color: "var(--accent)", textTransform: "uppercase", letterSpacing: "0.04em" }}>
                1 · Audit Scope &amp; Statutes
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: "0.65rem" }}>
                <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
                  Compliance Category
                  <select value={category} onChange={(e) => setCategory(e.target.value)}>
                    {categories.map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </select>
                </label>
                <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
                  Report Title (Optional)
                  <input placeholder="e.g., Q4 Privacy & HR Audit" value={title} onChange={(e) => setTitle(e.target.value)} />
                </label>
                <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
                  Link to Case (Optional)
                  <select value={matterId} onChange={(e) => setMatterId(e.target.value)}>
                    <option value="">Standalone Assessment</option>
                    {matters.map((m) => (
                      <option key={m.id} value={m.id}>{m.title}</option>
                    ))}
                  </select>
                </label>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: "0.5rem" }}>
                {FRAMEWORKS.map((fw) => {
                  const selected = selectedFw.includes(fw.id);
                  return (
                    <button
                      key={fw.id}
                      type="button"
                      onClick={() => toggleFw(fw.id)}
                      style={{
                        textAlign: "left",
                        padding: "0.6rem 0.75rem",
                        borderRadius: 9,
                        border: `1px solid ${selected ? "var(--accent)" : "var(--border)"}`,
                        background: selected ? "var(--accent-soft)" : "var(--surface)",
                        cursor: "pointer",
                        display: "grid",
                        gap: 2,
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: "0.82rem", fontWeight: 600, color: selected ? "var(--accent)" : "var(--text)" }}>
                        <span>{fw.label}</span>
                        {selected && <Check size={14} />}
                      </div>
                      <span style={{ fontSize: "0.73rem", color: "var(--text-muted)" }}>{fw.hint}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Step 2: Evidence & Context */}
            <div style={{ display: "grid", gap: "0.75rem", padding: "0.95rem", borderRadius: 10, background: "var(--surface-alt)", border: "1px solid var(--border)" }}>
              <div style={{ fontSize: "0.76rem", fontWeight: 700, color: "var(--accent)", textTransform: "uppercase", letterSpacing: "0.04em" }}>
                2 · Business Context &amp; Document Upload
              </div>
              <textarea
                rows={2}
                placeholder="Describe business operations, data collection flows, employee rules, or legal obligations..."
                value={businessContext}
                onChange={(e) => setBusinessContext(e.target.value)}
              />

              <label
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOver(true);
                }}
                onDragLeave={() => setDragOver(false)}
                onDrop={handleDrop}
                style={{
                  border: `2px dashed ${dragOver ? "var(--accent)" : "var(--border-strong)"}`,
                  background: dragOver ? "var(--accent-soft)" : "var(--surface)",
                  borderRadius: 10,
                  padding: "1rem",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  flexWrap: "wrap",
                  gap: "0.75rem",
                  cursor: "pointer",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: "0.65rem" }}>
                  <div style={{ width: 36, height: 36, borderRadius: 8, background: "var(--accent-soft)", color: "var(--accent)", display: "flex", alignItems: "center", justifyContent: "center" }}>
                    <FileUp size={17} />
                  </div>
                  <div>
                    <div style={{ fontSize: "0.85rem", fontWeight: 600 }}>
                      {docFile ? docFile.name : "Drag & drop or click to upload PDF, DOCX, or TXT"}
                    </div>
                    <div style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                      {docFile ? `${Math.max(1, Math.round(docFile.size / 1024))} KB selected` : "Privacy policies, terms of service, employment contracts, vendor agreements"}
                    </div>
                  </div>
                </div>
                {docFile ? (
                  <button
                    type="button"
                    className="nm-btn nm-btn-secondary"
                    onClick={(e) => {
                      e.preventDefault();
                      setDocFile(null);
                    }}
                  >
                    <X size={14} /> Remove
                  </button>
                ) : (
                  <span className="nm-btn nm-btn-secondary">Browse File</span>
                )}
                <input
                  type="file"
                  accept=".pdf,.docx,.txt,.md"
                  onChange={(e) => setDocFile(e.target.files?.[0] ?? null)}
                  style={{ display: "none" }}
                />
              </label>

              <textarea
                rows={4}
                placeholder="Or paste policy / agreement text directly..."
                value={docText}
                onChange={(e) => setDocText(e.target.value)}
              />
            </div>

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}>
              <label style={{ display: "inline-flex", alignItems: "center", gap: 7, fontSize: "0.84rem", cursor: "pointer" }}>
                <input type="checkbox" checked={saveReport} onChange={(e) => setSaveReport(e.target.checked)} />
                Save report to Compliance History
              </label>
              <button type="submit" disabled={loading} className="nm-btn nm-btn-primary" style={{ padding: "0.6rem 1.25rem" }}>
                <ShieldCheck size={15} /> {loading ? "Analyzing Against Indian Statutes..." : "Run Compliance Assessment"}
              </button>
            </div>
          </form>
        )}

        {loading && (
          <div className="nm-card" style={{ padding: "1.25rem", display: "grid", gap: "0.7rem" }}>
            <div className="nm-skeleton" style={{ height: 18, width: "40%" }} />
            <div className="nm-skeleton" style={{ height: 14, width: "90%" }} />
            <div className="nm-skeleton" style={{ height: 64, width: "100%" }} />
          </div>
        )}

        {!activeReport && !loading && !showForm && (
          <EmptyState
            icon={<ShieldCheck size={22} />}
            title="No compliance report selected"
            description="Select a saved report on the left or run a new compliance assessment."
            action={
              <button type="button" className="nm-btn nm-btn-primary" onClick={() => setShowForm(true)}>
                <Plus size={14} /> New Assessment
              </button>
            }
          />
        )}

        {activeReport && !loading && (
          <div className="nm-card" style={{ padding: "1.25rem", display: "grid", gap: "1.05rem" }}>
            {/* Preliminary Disclaimer Banner */}
            <div style={{ padding: "0.75rem 0.95rem", borderRadius: 9, background: "var(--warn-bg)", border: "1px solid var(--warn-border)", color: "var(--warn-text)", fontSize: "0.8rem", display: "flex", gap: "0.55rem", alignItems: "center" }}>
              <ShieldAlert size={16} style={{ flexShrink: 0 }} />
              <span>{String(activeReport.disclaimer || "Preliminary AI assessment only — not formal legal compliance certification.")}</span>
            </div>

            {/* Report Summary + Readiness Meter */}
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "1rem", borderBottom: "1px solid var(--border)", paddingBottom: "1rem" }}>
              <div style={{ flex: 1, minWidth: 240 }}>
                <div style={{ display: "flex", alignItems: "center", gap: "0.55rem", flexWrap: "wrap" }}>
                  <h3 style={{ margin: 0, fontSize: "1.12rem" }}>{String(activeReport.title || activeReport.category)}</h3>
                  <StatusBadge status={String(activeReport.overall_status)} />
                </div>
                <p style={{ margin: "0.4rem 0 0", fontSize: "0.86rem", color: "var(--text-secondary)", lineHeight: 1.55 }}>
                  {String(activeReport.summary || "")}
                </p>
                {activeReport.document_filename ? (
                  <div style={{ display: "inline-flex", alignItems: "center", gap: 5, marginTop: "0.45rem", fontSize: "0.76rem", color: "var(--text-muted)" }}>
                    <FileText size={13} /> Document: {String(activeReport.document_filename)}
                  </div>
                ) : null}
              </div>

              <div style={{ display: "grid", gap: "0.5rem", justifyItems: "end" }}>
                <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap" }}>
                  <button type="button" className="nm-btn nm-btn-secondary" onClick={() => void copySummaryText()}>
                    {copiedSummary ? <Check size={14} /> : <Copy size={14} />}
                    {copiedSummary ? "Copied" : "Copy Summary"}
                  </button>
                  <button type="button" className="nm-btn nm-btn-secondary" onClick={exportReportMarkdown}>
                    <Download size={14} /> Export Report (.md)
                  </button>
                </div>
                <div style={{ width: 210, padding: "0.55rem 0.75rem", borderRadius: 8, background: "var(--surface-alt)", border: "1px solid var(--border)" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.75rem", marginBottom: 4 }}>
                    <span style={{ color: "var(--text-muted)" }}>Checkpoints Passed</span>
                    <strong>{compliantPct}%</strong>
                  </div>
                  <div style={{ height: 6, borderRadius: 999, background: "var(--border)", overflow: "hidden" }}>
                    <div style={{ height: "100%", width: `${compliantPct}%`, background: compliantPct >= 70 ? "var(--ok-text)" : compliantPct >= 40 ? "var(--warn-text)" : "var(--danger-text)" }} />
                  </div>
                </div>
              </div>
            </div>

            {/* 4 Interactive Compliance Category Cards */}
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(175px, 1fr))", gap: "0.65rem" }}>
              {BUCKET_META.map((b) => {
                const count = counts[b.key] ?? 0;
                const active = activeBucket === b.key;
                return (
                  <button
                    key={b.key}
                    type="button"
                    onClick={() => setActiveBucket(active ? "all" : b.key)}
                    style={{
                      padding: "0.8rem 0.85rem",
                      textAlign: "left",
                      cursor: "pointer",
                      borderRadius: 10,
                      border: `1px solid ${active ? b.border : "var(--border)"}`,
                      borderLeft: `4px solid ${b.border}`,
                      background: active ? b.bg : "var(--surface-alt)",
                      display: "grid",
                      gap: 3,
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <span style={{ fontSize: "0.78rem", fontWeight: 600, color: active ? b.text : "var(--text)" }}>{b.key}</span>
                      <strong style={{ fontSize: "1.2rem", color: b.text }}>{count}</strong>
                    </div>
                    <span style={{ fontSize: "0.71rem", color: "var(--text-muted)" }}>{b.desc}</span>
                  </button>
                );
              })}
            </div>

            {/* Findings Search & Reset Filter */}
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
              <div style={{ position: "relative", flex: 1, minWidth: 220 }}>
                <input
                  placeholder="Search findings, statutes, or corrective actions..."
                  value={findingSearch}
                  onChange={(e) => setFindingSearch(e.target.value)}
                  style={{ width: "100%", paddingLeft: "2rem" }}
                />
                <Search size={14} color="var(--text-muted)" style={{ position: "absolute", left: 10, top: "50%", transform: "translateY(-50%)" }} />
              </div>
              {activeBucket !== "all" && (
                <button type="button" className="nm-btn nm-btn-secondary" onClick={() => setActiveBucket("all")}>
                  Show All ({findings.length})
                </button>
              )}
            </div>

            {/* Findings List */}
            {filteredFindings.length === 0 ? (
              <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--text-muted)" }}>
                No findings in this filter.
              </p>
            ) : (
              <div style={{ display: "grid", gap: "0.7rem" }}>
                {filteredFindings.map((f, idx) => (
                  <div key={idx} style={{ padding: "0.95rem 1.05rem", borderRadius: 10, border: "1px solid var(--border)", background: "var(--surface-alt)", display: "grid", gap: "0.5rem" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "0.5rem", flexWrap: "wrap" }}>
                      <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flex: 1 }}>
                        {f.status === "Compliant" ? (
                          <CheckCircle2 size={17} color="var(--ok-text)" style={{ flexShrink: 0 }} />
                        ) : f.status === "Requires Further Review" ? (
                          <HelpCircle size={17} color="var(--info-text)" style={{ flexShrink: 0 }} />
                        ) : (
                          <AlertTriangle size={17} color="var(--danger-text)" style={{ flexShrink: 0 }} />
                        )}
                        <strong style={{ fontSize: "0.91rem" }}>{String(f.title)}</strong>
                      </div>
                      <div style={{ display: "flex", gap: "0.35rem" }}>
                        <StatusBadge status={String(f.status)} />
                        <StatusBadge status={String(f.risk_level || "Medium")} />
                      </div>
                    </div>

                    <div style={{ fontSize: "0.8rem", color: "var(--accent)", fontWeight: 600 }}>
                      Legal Reference: {String(f.legal_reference || "General regulatory review")}
                    </div>

                    <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--text-secondary)", lineHeight: 1.55 }}>
                      {String(f.explanation || "")}
                    </p>

                    {f.source_excerpt ? (
                      <div style={{ padding: "0.5rem 0.7rem", borderRadius: 7, background: "var(--surface)", border: "1px solid var(--border)", fontSize: "0.78rem", color: "var(--text-muted)", fontStyle: "italic" }}>
                        Indexed Statutory Basis: &ldquo;{String(f.source_excerpt)}&rdquo;
                      </div>
                    ) : null}

                    {f.corrective_action ? (
                      <div style={{ padding: "0.6rem 0.75rem", borderRadius: 8, background: "var(--ok-bg)", border: "1px solid var(--ok-border)", color: "var(--ok-text)", fontSize: "0.82rem" }}>
                        <strong>Recommended Corrective Action:</strong> {String(f.corrective_action)}
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Compliance Report"
        message={`Permanently delete "${deleteTarget?.title || ""}" from your saved compliance reports?`}
        confirmLabel="Delete Report"
        onConfirm={() => void confirmDeleteReport()}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
