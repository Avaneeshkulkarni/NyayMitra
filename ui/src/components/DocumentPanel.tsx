"use client";

import { useState } from "react";
import { postDocumentAnalyze } from "../lib/api";

export function DocumentPanel() {
  const [docText, setDocText] = useState("");
  const [mode, setMode] = useState<"contract" | "compliance" | "entities" | "contradictions">("contract");
  const [framework, setFramework] = useState("DPDP Act");
  const [loading, setLoading] = useState(false);
  const [output, setOutput] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleAnalyze(e: React.FormEvent) {
    e.preventDefault();
    if (docText.trim().length < 10) return;
    setLoading(true);
    setError(null);
    try {
      const res = await postDocumentAnalyze({
        document: docText,
        mode,
        framework,
      });
      setOutput(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analysis failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section>
      <form onSubmit={handleAnalyze} style={{ display: "grid", gap: "0.75rem" }}>
        <textarea
          rows={6}
          value={docText}
          onChange={(e) => setDocText(e.target.value)}
          placeholder="Paste contract, privacy policy, or legal notice text (processed in-memory only; never logged or stored)..."
          style={{ padding: "0.75rem", borderRadius: 6, border: "1px solid #cbd5e1", fontSize: "0.9rem" }}
        />
        <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
          <select
            value={mode}
            onChange={(e) => setMode(e.target.value as "contract" | "compliance" | "entities" | "contradictions")}
            style={{ padding: "0.5rem", borderRadius: 6, border: "1px solid #cbd5e1" }}
          >
            <option value="contract">Contract Risk &amp; Clause Review</option>
            <option value="compliance">Statutory Compliance Check</option>
            <option value="entities">Legal Entity Extraction (NER)</option>
            <option value="contradictions">Contradiction Detector</option>
          </select>
          {mode === "compliance" && (
            <select
              value={framework}
              onChange={(e) => setFramework(e.target.value)}
              style={{ padding: "0.5rem", borderRadius: 6, border: "1px solid #cbd5e1" }}
            >
              <option value="DPDP Act">DPDP Act, 2023</option>
              <option value="IT Act">IT Act, 2000</option>
              <option value="Consumer Protection Act">Consumer Protection Act, 2019</option>
              <option value="Labour Laws">Indian Labour Laws</option>
            </select>
          )}
          <button
            type="submit"
            disabled={loading}
            style={{
              padding: "0.55rem 1.25rem",
              borderRadius: 6,
              border: "none",
              background: "#0f766e",
              color: "#fff",
              fontWeight: 600,
              cursor: "pointer",
            }}
          >
            {loading ? "Analyzing..." : "Analyze Document"}
          </button>
        </div>
      </form>

      {error && <p style={{ color: "#b91c1c", marginTop: "1rem" }}>Error: {error}</p>}

      {output && (
        <pre
          style={{
            marginTop: "1rem",
            background: "#0f172a",
            color: "#e2e8f0",
            padding: "1rem",
            borderRadius: 8,
            overflowX: "auto",
            fontSize: "0.82rem",
          }}
        >
          {JSON.stringify(output, null, 2)}
        </pre>
      )}
    </section>
  );
}
