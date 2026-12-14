"use client";

import { useState } from "react";
import { downloadRedlinedDoc, postRedline } from "../lib/api";

export function RedlinePanel() {
  const [title, setTitle] = useState("Revised Commercial Agreement");
  const [docText, setDocText] = useState("");
  const [clauses, setClauses] = useState<Record<string, unknown>[]>([]);
  const [revisions, setRevisions] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleAnalyze(e: React.FormEvent) {
    e.preventDefault();
    if (docText.trim().length < 10) return;
    setLoading(true);
    setError(null);
    try {
      const res = await postRedline(docText);
      const cls = (res.clauses as Record<string, unknown>[]) ?? [];
      setClauses(cls);
      const initialRevs: Record<string, string> = {};
      for (const c of cls) {
        initialRevs[String(c.clause_id)] = String(c.recommended_text || c.original_text || "");
      }
      setRevisions(initialRevs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Redlining failed");
    } finally {
      setLoading(false);
    }
  }

  async function handleExport(fmt: "pdf" | "docx") {
    try {
      const blob = await downloadRedlinedDoc({
        title,
        document: docText,
        manual_revisions: revisions,
        export_format: fmt,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `nyayamitra_redlined.${fmt}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed");
    }
  }

  return (
    <section style={{ display: "grid", gap: "1rem" }}>
      <form onSubmit={handleAnalyze} style={{ display: "grid", gap: "0.75rem" }}>
        <input
          type="text"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Document Title for Export"
        />
        <textarea
          rows={6}
          value={docText}
          onChange={(e) => setDocText(e.target.value)}
          placeholder="Paste contract or legal agreement for inline risk redlining, manual revision editing, and PDF/DOCX export..."
        />
        <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
          <button
            type="submit"
            disabled={loading}
            style={{ padding: "0.55rem 1.25rem", borderRadius: 6, border: "none", background: "var(--accent)", color: "#fff", fontWeight: 600, cursor: "pointer" }}
          >
            {loading ? "Redlining..." : "Analyze & Generate Redlines"}
          </button>
          {clauses.length > 0 && (
            <>
              <button
                type="button"
                onClick={() => void handleExport("pdf")}
                style={{ padding: "0.55rem 1rem", borderRadius: 6, border: "1px solid var(--border)", background: "var(--surface-alt)", color: "var(--text)", cursor: "pointer" }}
              >
                Download Redlined PDF
              </button>
              <button
                type="button"
                onClick={() => void handleExport("docx")}
                style={{ padding: "0.55rem 1rem", borderRadius: 6, border: "1px solid var(--border)", background: "var(--surface-alt)", color: "var(--text)", cursor: "pointer" }}
              >
                Download Redlined DOCX
              </button>
            </>
          )}
        </div>
      </form>

      {error && <p style={{ color: "var(--danger-text)" }}>{error}</p>}

      {clauses.length > 0 && (
        <div style={{ display: "grid", gap: "0.85rem" }}>
          {clauses.map((cl) => {
            const cid = String(cl.clause_id);
            const risk = String(cl.risk);
            return (
              <div key={cid} style={{ padding: "0.9rem", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface-alt)", display: "grid", gap: "0.5rem" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong>{cid} — {String(cl.clause_type)}</strong>
                  <span
                    style={{
                      padding: "0.2rem 0.6rem",
                      borderRadius: 999,
                      fontSize: "0.78rem",
                      fontWeight: 700,
                      background: risk === "high" ? "var(--danger-bg)" : risk === "medium" ? "var(--warn-bg)" : "var(--ok-bg)",
                      color: risk === "high" ? "var(--danger-text)" : risk === "medium" ? "var(--warn-text)" : "var(--ok-text)",
                    }}
                  >
                    {risk.toUpperCase()} RISK
                  </span>
                </div>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "0.75rem" }}>
                  <div>
                    <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", marginBottom: 4 }}>Original Text</div>
                    <div style={{ padding: "0.6rem", borderRadius: 6, background: "var(--surface)", border: "1px solid var(--border)", fontSize: "0.86rem" }}>
                      {String(cl.original_text)}
                    </div>
                  </div>
                  <div>
                    <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", marginBottom: 4 }}>Recommended / Editable Revision</div>
                    <textarea
                      rows={3}
                      style={{ width: "100%", fontSize: "0.86rem" }}
                      value={revisions[cid] ?? ""}
                      onChange={(e) => setRevisions((prev) => ({ ...prev, [cid]: e.target.value }))}
                    />
                  </div>
                </div>
                <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                  <strong>AI Rationale:</strong> {String(cl.rationale)}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
