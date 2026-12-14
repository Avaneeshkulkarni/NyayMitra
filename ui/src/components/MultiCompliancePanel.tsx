"use client";

import { useState } from "react";
import { postMultiCompliance } from "../lib/api";

const SECTORS = [
  ["DPDP Act", "Data Privacy (DPDP Act, 2023)"],
  ["IT Act", "Cyber & Intermediary (IT Act, 2000)"],
  ["Consumer Protection Act", "Consumer Protection Act, 2019"],
  ["Labour Laws", "Indian Labour & POSH Laws"],
] as const;

export function MultiCompliancePanel() {
  const [selected, setSelected] = useState<string[]>(["DPDP Act", "Labour Laws"]);
  const [documentText, setDocumentText] = useState("");
  const [loading, setLoading] = useState(false);
  const [report, setReport] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);

  function toggleFramework(fw: string) {
    setSelected((prev) =>
      prev.includes(fw) ? prev.filter((item) => item !== fw) : [...prev, fw]
    );
  }

  async function handleRun(e: React.FormEvent) {
    e.preventDefault();
    if (documentText.trim().length < 10) return;
    setLoading(true);
    setError(null);
    try {
      setReport(await postMultiCompliance({ document: documentText, frameworks: selected }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Compliance check failed");
    } finally {
      setLoading(false);
    }
  }

  const issues = (report?.issues ?? []) as Record<string, unknown>[];

  return (
    <section style={{ display: "grid", gap: "1rem" }}>
      <form onSubmit={handleRun} style={{ display: "grid", gap: "0.75rem" }}>
        <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap" }}>
          {SECTORS.map(([id, label]) => (
            <label key={id} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: "0.88rem" }}>
              <input
                type="checkbox"
                checked={selected.includes(id)}
                onChange={() => toggleFramework(id)}
              />
              {label}
            </label>
          ))}
        </div>
        <textarea
          rows={6}
          value={documentText}
          onChange={(e) => setDocumentText(e.target.value)}
          placeholder="Paste agreement, privacy policy, or employment contract for multi-sector compliance audit..."
        />
        <div>
          <button
            type="submit"
            disabled={loading}
            style={{ padding: "0.55rem 1.25rem", borderRadius: 6, border: "none", background: "var(--accent)", color: "#fff", fontWeight: 600, cursor: "pointer" }}
          >
            {loading ? "Auditing..." : "Run Multi-Sector Compliance Audit"}
          </button>
        </div>
      </form>

      {error && <p style={{ color: "var(--danger-text)" }}>{error}</p>}

      {report && (
        <div style={{ display: "grid", gap: "0.75rem" }}>
          <div style={{ padding: "0.85rem", borderRadius: 8, background: "var(--surface-alt)", border: "1px solid var(--border)" }}>
            <strong>Non-Compliance Issues: {String(report.non_compliance_issue_count)}</strong>
            <span style={{ marginLeft: "1rem", color: "var(--text-muted)", fontSize: "0.85rem" }}>
              Focus Areas: {((report.focus_areas as string[]) || []).join(", ") || "None"}
            </span>
          </div>

          {issues.map((iss, idx) => (
            <div key={idx} style={{ padding: "0.9rem", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: "0.5rem", flexWrap: "wrap" }}>
                <strong>{String(iss.rule_id)} — {String(iss.reference_code)}</strong>
                <span
                  style={{
                    padding: "0.2rem 0.6rem",
                    borderRadius: 999,
                    fontSize: "0.78rem",
                    fontWeight: 700,
                    background: iss.risk_priority === "Critical" || iss.risk_priority === "High" ? "var(--danger-bg)" : "var(--warn-bg)",
                    color: iss.risk_priority === "Critical" || iss.risk_priority === "High" ? "var(--danger-text)" : "var(--warn-text)",
                  }}
                >
                  {String(iss.risk_priority)} Priority ({String(iss.status)})
                </span>
              </div>
              <p style={{ margin: "0.45rem 0", fontSize: "0.9rem" }}>{String(iss.issue_description)}</p>
              <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                <strong>Locations:</strong> {((iss.clause_locations as string[]) || []).join(", ")}
              </div>
              {iss.recommended_fix ? (
                <div style={{ marginTop: "0.45rem", padding: "0.55rem", borderRadius: 6, background: "var(--ok-bg)", color: "var(--ok-text)", fontSize: "0.85rem" }}>
                  <strong>Recommended AI Fix:</strong> {String(iss.recommended_fix)}
                </div>
              ) : null}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
