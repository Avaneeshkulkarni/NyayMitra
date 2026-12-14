"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileUp,
  HelpCircle,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import {
  analyzeCompliance,
  deleteComplianceReport,
  getComplianceCategories,
  getComplianceReport,
  listComplianceReports,
} from "../lib/api";
import { StatusBadge } from "./AppUI";

const FRAMEWORKS = [
  "DPDP Act",
  "IT Act",
  "Consumer Protection Act",
  "Labour Laws",
];

const BUCKET_ORDER = [
  "Non-Compliant",
  "Partially Compliant",
  "Requires Further Review",
  "Compliant",
] as const;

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
  const [category, setCategory] = useState("Data Privacy & DPDP Act 2023");
  const [selectedFw, setSelectedFw] = useState<string[]>(["DPDP Act", "IT Act", "Labour Laws"]);
  const [title, setTitle] = useState("");
  const [businessContext, setBusinessContext] = useState("");
  const [docText, setDocText] = useState("");
  const [docFile, setDocFile] = useState<File | null>(null);
  const [saveReport, setSaveReport] = useState(true);
  const [loading, setLoading] = useState(false);

  const [reports, setReports] = useState<Record<string, unknown>[]>([]);
  const [activeReport, setActiveReport] = useState<Record<string, unknown> | null>(null);
  const [activeBucket, setActiveBucket] = useState<string>("all");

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
        const c = await getComplianceCategories();
        if (c.categories.length > 0) setCategories(c.categories);
      } catch {
        // ignore
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  function toggleFw(fw: string) {
    setSelectedFw((prev) => (prev.includes(fw) ? prev.filter((f) => f !== fw) : [...prev, fw]));
  }

  async function handleRun(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    try {
      const fd = new FormData();
      fd.append("category", category);
      fd.append("title", title);
      fd.append("frameworks", JSON.stringify(selectedFw));
      fd.append("business_context", businessContext);
      fd.append("document_text", docText);
      fd.append("save_report", String(saveReport));
      if (docFile) fd.append("file", docFile);

      const res = await analyzeCompliance(token, fd);
      setActiveReport(res);
      setActiveBucket("all");
      onToast("success", saveReport ? "Compliance assessment complete and saved." : "Compliance assessment complete.");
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
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to load report");
    }
  }

  const findings = (activeReport?.findings ?? []) as Record<string, unknown>[];
  const counts = (activeReport?.counts ?? {}) as Record<string, number>;
  const filteredFindings =
    activeBucket === "all" ? findings : findings.filter((f) => String(f.status) === activeBucket);

  return (
    <div style={{ display: "grid", gridTemplateColumns: "minmax(240px, 280px) 1fr", gap: "1rem", alignItems: "start" }}>
      {/* Saved Reports History */}
      <aside className="nm-card" style={{ padding: "0.9rem", display: "grid", gap: "0.7rem", maxHeight: "80vh", overflowY: "auto" }}>
        <div style={{ fontSize: "0.78rem", fontWeight: 600, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.04em" }}>
          Saved Compliance Reports ({reports.length})
        </div>
        {reports.length === 0 ? (
          <p style={{ margin: 0, fontSize: "0.82rem", color: "var(--text-muted)" }}>
            Run an audit with &ldquo;Save Report&rdquo; checked to revisit past assessments.
          </p>
        ) : (
          <div style={{ display: "grid", gap: "0.45rem" }}>
            {reports.map((r) => {
              const rid = String(r.id);
              return (
                <div
                  key={rid}
                  onClick={() => void openSavedReport(rid)}
                  style={{
                    padding: "0.65rem",
                    borderRadius: 8,
                    border: "1px solid var(--border)",
                    background: "var(--surface-alt)",
                    cursor: "pointer",
                    display: "grid",
                    gap: "0.3rem",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 6 }}>
                    <strong style={{ fontSize: "0.82rem" }}>{String(r.title)}</strong>
                    <button
                      type="button"
                      onClick={async (e) => {
                        e.stopPropagation();
                        await deleteComplianceReport(token, rid);
                        await refreshReports();
                        onToast("success", "Report deleted.");
                      }}
                      style={{ background: "none", border: "none", color: "var(--text-muted)", cursor: "pointer", padding: 2 }}
                      aria-label="Delete report"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <StatusBadge status={String(r.overall_status)} />
                    <span style={{ fontSize: "0.72rem", color: "var(--text-muted)" }}>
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
        <form onSubmit={handleRun} className="nm-card" style={{ padding: "1.2rem", display: "grid", gap: "0.85rem" }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.75rem" }}>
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
              <input placeholder="e.g., Q4 Vendor Privacy & Labour Audit" value={title} onChange={(e) => setTitle(e.target.value)} />
            </label>
          </div>

          <div style={{ display: "flex", gap: "0.85rem", flexWrap: "wrap", alignItems: "center" }}>
            <span style={{ fontSize: "0.82rem", fontWeight: 600 }}>Statutes / Frameworks:</span>
            {FRAMEWORKS.map((fw) => (
              <label key={fw} style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: "0.83rem", cursor: "pointer" }}>
                <input type="checkbox" checked={selectedFw.includes(fw)} onChange={() => toggleFw(fw)} />
                {fw}
              </label>
            ))}
          </div>

          <textarea
            rows={3}
            placeholder="Describe business operations, data flows, employee policies, or specific legal compliance context..."
            value={businessContext}
            onChange={(e) => setBusinessContext(e.target.value)}
          />

          <div style={{ display: "grid", gap: "0.5rem" }}>
            <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.82rem", fontWeight: 500 }}>
              <FileUp size={15} color="var(--accent)" />
              Upload Compliance Document (PDF, DOCX, TXT) or paste policy text below:
            </label>
            <input type="file" accept=".pdf,.docx,.txt,.md" onChange={(e) => setDocFile(e.target.files?.[0] ?? null)} />
            <textarea
              rows={4}
              placeholder="Or paste privacy policy, contract, employee handbook, or terms text..."
              value={docText}
              onChange={(e) => setDocText(e.target.value)}
            />
          </div>

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}>
            <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: "0.84rem", cursor: "pointer" }}>
              <input type="checkbox" checked={saveReport} onChange={(e) => setSaveReport(e.target.checked)} />
              Save report to Compliance History
            </label>
            <button type="submit" disabled={loading} className="nm-btn nm-btn-primary">
              {loading ? "Running AI Compliance Check..." : "Run Compliance Assessment"}
            </button>
          </div>
        </form>

        {activeReport && (
          <div className="nm-card" style={{ padding: "1.2rem", display: "grid", gap: "1rem" }}>
            <div style={{ padding: "0.75rem 0.9rem", borderRadius: 8, background: "var(--warn-bg)", border: "1px solid var(--warn-border)", color: "var(--warn-text)", fontSize: "0.8rem", display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <ShieldAlert size={16} style={{ flexShrink: 0 }} />
              <span>{String(activeReport.disclaimer || "Preliminary AI assessment only — not formal legal compliance certification.")}</span>
            </div>

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
              <div>
                <h3 style={{ margin: 0 }}>{String(activeReport.title || activeReport.category)}</h3>
                <p style={{ margin: "0.25rem 0 0", fontSize: "0.84rem", color: "var(--text-secondary)" }}>
                  {String(activeReport.summary || "")}
                </p>
              </div>
              <StatusBadge status={String(activeReport.overall_status)} />
            </div>

            {/* 4 Required Compliance Buckets */}
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: "0.6rem" }}>
              {BUCKET_ORDER.map((bucket) => {
                const count = counts[bucket] ?? 0;
                const active = activeBucket === bucket;
                return (
                  <button
                    key={bucket}
                    type="button"
                    onClick={() => setActiveBucket(active ? "all" : bucket)}
                    className="nm-card"
                    style={{
                      padding: "0.75rem",
                      textAlign: "left",
                      cursor: "pointer",
                      borderColor: active ? "var(--accent)" : "var(--border)",
                      background: active ? "var(--accent-soft)" : "var(--surface-alt)",
                    }}
                  >
                    <div style={{ fontSize: "0.76rem", color: "var(--text-muted)", fontWeight: 500 }}>{bucket}</div>
                    <div style={{ fontSize: "1.35rem", fontWeight: 700, marginTop: 2 }}>{count}</div>
                  </button>
                );
              })}
            </div>

            {/* Findings List */}
            <div style={{ display: "grid", gap: "0.65rem" }}>
              {filteredFindings.map((f, idx) => (
                <div key={idx} style={{ padding: "0.9rem", borderRadius: 10, border: "1px solid var(--border)", background: "var(--surface-alt)", display: "grid", gap: "0.45rem" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "0.5rem", flexWrap: "wrap" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
                      {f.status === "Compliant" ? (
                        <CheckCircle2 size={16} color="var(--ok-text)" />
                      ) : f.status === "Requires Further Review" ? (
                        <HelpCircle size={16} color="var(--info-text)" />
                      ) : (
                        <AlertTriangle size={16} color="var(--danger-text)" />
                      )}
                      <strong style={{ fontSize: "0.9rem" }}>{String(f.title)}</strong>
                    </div>
                    <div style={{ display: "flex", gap: "0.35rem" }}>
                      <StatusBadge status={String(f.status)} />
                      <StatusBadge status={String(f.risk_level || "Medium")} />
                    </div>
                  </div>
                  <div style={{ fontSize: "0.8rem", color: "var(--accent)", fontWeight: 600 }}>
                    Legal Reference: {String(f.legal_reference || "General regulatory review")}
                  </div>
                  <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--text-secondary)", lineHeight: 1.5 }}>
                    {String(f.explanation || "")}
                  </p>
                  {f.corrective_action ? (
                    <div style={{ padding: "0.55rem 0.75rem", borderRadius: 8, background: "var(--ok-bg)", color: "var(--ok-text)", fontSize: "0.82rem" }}>
                      <strong>Suggested Corrective Action:</strong> {String(f.corrective_action)}
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
