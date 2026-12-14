"use client";

import { useState } from "react";
import { postChat, type ChatResponse } from "../lib/api";

export function ChatPanel() {
  const [query, setQuery] = useState("");
  const [docType, setDocType] = useState<"" | "statute" | "judgment" | "scheme">("");
  const [language, setLanguage] = useState<"auto" | "en" | "hi" | "mr">("auto");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ChatResponse | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await postChat(null, {
        query: query.trim(),
        doc_type: docType || null,
        language,
      });
      setResult(resp);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reach API");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section>
      <form onSubmit={handleSubmit} style={{ display: "grid", gap: "0.75rem" }}>
        <textarea
          rows={3}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Ask in English, Hindi (e.g. आरटीआई की समय सीमा क्या है?), or Marathi (e.g. लाडकी बहीण योजना पात्रता काय आहे?)..."
          style={{ padding: "0.75rem", borderRadius: 6, border: "1px solid #cbd5e1", fontSize: "0.95rem" }}
        />
        <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap", alignItems: "center" }}>
          <select
            value={docType}
            onChange={(e) => setDocType(e.target.value as "" | "statute" | "judgment" | "scheme")}
            style={{ padding: "0.5rem", borderRadius: 6, border: "1px solid #cbd5e1" }}
          >
            <option value="">Auto Route (All Sources)</option>
            <option value="statute">Statutes (India Code)</option>
            <option value="judgment">Case Law (SC / HC)</option>
            <option value="scheme">Government Schemes</option>
          </select>
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value as "auto" | "en" | "hi" | "mr")}
            style={{ padding: "0.5rem", borderRadius: 6, border: "1px solid #cbd5e1" }}
          >
            <option value="auto">Language: Auto-detect</option>
            <option value="en">English</option>
            <option value="hi">Hindi (हिन्दी)</option>
            <option value="mr">Marathi (मराठी)</option>
          </select>
          <button
            type="submit"
            disabled={loading}
            style={{
              padding: "0.55rem 1.25rem",
              borderRadius: 6,
              border: "none",
              background: "#1d4ed8",
              color: "#fff",
              fontWeight: 600,
              cursor: "pointer",
            }}
          >
            {loading ? "Searching..." : "Ask NyayaMitra"}
          </button>
        </div>
      </form>

      {error && (
        <p style={{ color: "#b91c1c", marginTop: "1rem" }}>Error: {error}</p>
      )}

      {result && (
        <div style={{ marginTop: "1.25rem", display: "grid", gap: "1rem" }}>
          <div style={{ background: "#f8fafc", padding: "1rem", borderRadius: 8, border: "1px solid #e2e8f0" }}>
            <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", fontSize: "0.8rem", color: "#475569", marginBottom: "0.5rem" }}>
              <span>Source: <strong>{result.retrieval_source === "live_official_fallback" ? "Live Official Web (.gov.in/.nic.in)" : result.retrieval_source === "refused" ? "Refused (Low Confidence)" : "Local Index"}</strong></span>
              <span>| Intent: <strong>{result.intent}</strong></span>
              <span>| Lang: <strong>{result.detected_language}</strong></span>
              <span>| Citations Verified: <strong>{result.citation_verified ? "Yes" : "Flagged"}</strong></span>
              <span>| {result.latency_ms} ms</span>
            </div>
            <pre style={{ whiteSpace: "pre-wrap", fontFamily: "inherit", margin: 0, lineHeight: 1.55 }}>
              {result.answer}
            </pre>
          </div>

          {result.official_urls && result.official_urls.length > 0 && (
            <div>
              <h3 style={{ margin: "0 0 0.5rem 0", fontSize: "0.95rem" }}>Verified Official Portal Links</h3>
              <ul style={{ margin: 0, paddingLeft: "1.25rem", fontSize: "0.85rem" }}>
                {result.official_urls.map((item, idx) => (
                  <li key={idx}>
                    <a href={item.url} target="_blank" rel="noreferrer" style={{ color: "#1d4ed8" }}>
                      {item.title}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {result.citations.length > 0 && (
            <div>
              <h3 style={{ margin: "0 0 0.5rem 0", fontSize: "0.95rem" }}>Retrieved Sources</h3>
              <div style={{ display: "grid", gap: "0.5rem" }}>
                {result.citations.map((cit, idx) => (
                  <div
                    key={idx}
                    style={{ background: "#fff", padding: "0.75rem", borderRadius: 6, border: "1px solid #e2e8f0", fontSize: "0.85rem" }}
                  >
                    <strong>{cit.citation}</strong>{" "}
                    <span style={{ color: "#64748b" }}>
                      ({cit.source}{cit.last_updated ? `, Updated: ${cit.last_updated}` : ""})
                    </span>
                    <p style={{ margin: "0.35rem 0 0 0", color: "#334155" }}>{cit.excerpt}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
