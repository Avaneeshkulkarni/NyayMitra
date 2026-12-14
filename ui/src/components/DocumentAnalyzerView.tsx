"use client";

import { useEffect, useState } from "react";
import {
  Download,
  FileSearch,
  FileUp,
  GitCompare,
  Sparkles,
  Trash2,
} from "lucide-react";
import {
  analyzeRichDocument,
  compareDocuments,
  deleteAnalyzedDocument,
  downloadAnalyzedArtifact,
  getAnalyzedDocument,
  listAnalyzedDocuments,
  type AnalyzedDocumentResult,
  type HighlightSpan,
  type LayoutBlock,
} from "../lib/api";
import { StatusBadge } from "./AppUI";

const COLOR_META: Record<
  HighlightSpan["color"],
  { label: string; bgVar: string; borderVar: string }
> = {
  red: { label: "Critical Risks / Problematic", bgVar: "var(--hl-red-bg)", borderVar: "var(--hl-red-border)" },
  orange: { label: "Obligations / Concerning", bgVar: "var(--hl-orange-bg)", borderVar: "var(--hl-orange-border)" },
  yellow: { label: "Dates, Deadlines & Conditions", bgVar: "var(--hl-yellow-bg)", borderVar: "var(--hl-yellow-border)" },
  blue: { label: "Key Info, Parties & Statutes", bgVar: "var(--hl-blue-bg)", borderVar: "var(--hl-blue-border)" },
  green: { label: "Satisfactory / Balanced", bgVar: "var(--hl-green-bg)", borderVar: "var(--hl-green-border)" },
};

function renderBlockWithHighlights(
  originalText: string,
  block: LayoutBlock,
  highlights: HighlightSpan[],
  enabledColors: Record<string, boolean>,
  activeHighlightId: string | null,
  onSelectHighlight: (h: HighlightSpan) => void
) {
  const bStart = block.start;
  const bEnd = block.end;
  let cursor = bStart;
  const nodes: React.ReactNode[] = [];

  for (const h of highlights) {
    if (!enabledColors[h.color]) continue;
    if (h.end <= bStart || h.start >= bEnd) continue;
    const hs = Math.max(bStart, h.start);
    const he = Math.min(bEnd, h.end);
    if (hs > cursor) {
      nodes.push(<span key={`t-${cursor}`}>{originalText.slice(cursor, hs)}</span>);
    }
    if (he > hs) {
      const meta = COLOR_META[h.color];
      const isSelected = activeHighlightId === h.id;
      nodes.push(
        <mark
          key={h.id}
          onClick={() => onSelectHighlight(h)}
          title={`${h.title}: ${h.explanation}`}
          style={{
            background: meta.bgVar,
            color: "var(--text)",
            borderBottom: `2px solid ${meta.borderVar}`,
            outline: isSelected ? `2px solid ${meta.borderVar}` : "none",
            borderRadius: 4,
            padding: "1px 3px",
            cursor: "pointer",
          }}
        >
          {originalText.slice(hs, he)}
        </mark>
      );
    }
    cursor = Math.max(cursor, he);
  }
  if (cursor < bEnd) {
    nodes.push(<span key={`t-${cursor}`}>{originalText.slice(cursor, bEnd)}</span>);
  }
  return nodes;
}

interface Props {
  token: string;
  onToast: (type: "success" | "error" | "info", message: string) => void;
}

export function DocumentAnalyzerView({ token, onToast }: Props) {
  const [history, setHistory] = useState<Record<string, unknown>[]>([]);
  const [docFile, setDocFile] = useState<File | null>(null);
  const [pastedText, setPastedText] = useState("");
  const [filename, setFilename] = useState("contract_review.txt");
  const [loading, setLoading] = useState(false);

  const [result, setResult] = useState<AnalyzedDocumentResult | null>(null);
  const [viewTab, setViewTab] = useState<"highlighted" | "original" | "summary" | "compare">("highlighted");
  const [enabledColors, setEnabledColors] = useState<Record<string, boolean>>({
    red: true,
    orange: true,
    yellow: true,
    blue: true,
    green: true,
  });
  const [selectedHighlight, setSelectedHighlight] = useState<HighlightSpan | null>(null);

  // Version comparison
  const [compareB, setCompareB] = useState("");
  const [compareOut, setCompareOut] = useState<Record<string, unknown> | null>(null);

  async function refreshHistory() {
    try {
      const res = await listAnalyzedDocuments(token);
      setHistory(res.documents);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    void refreshHistory();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  async function handleAnalyze(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    try {
      const fd = new FormData();
      if (docFile) fd.append("file", docFile);
      if (pastedText.trim()) fd.append("text_content", pastedText);
      fd.append("filename", docFile?.name || filename);
      fd.append("save_to_history", "true");

      const res = await analyzeRichDocument(token, fd);
      setResult(res);
      setSelectedHighlight(res.highlights[0] ?? null);
      setViewTab("highlighted");
      onToast("success", "Document analyzed with 5-color visual highlights.");
      await refreshHistory();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Document analysis failed");
    } finally {
      setLoading(false);
    }
  }

  async function handleDownload(kind: "highlighted" | "report", fmt: "pdf" | "docx" | "html" | "md") {
    if (!result?.id) {
      onToast("error", "Please analyze and save a document first.");
      return;
    }
    try {
      const blob = await downloadAnalyzedArtifact(token, result.id, kind, fmt);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${result.filename.replace(/\.[^.]+$/, "")}_${kind}.${fmt}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Download failed");
    }
  }

  return (
    <div style={{ display: "grid", gridTemplateColumns: "minmax(220px, 260px) 1fr", gap: "1rem", alignItems: "start" }}>
      {/* History Sidebar */}
      <aside className="nm-card" style={{ padding: "0.9rem", display: "grid", gap: "0.7rem", maxHeight: "82vh", overflowY: "auto" }}>
        <div style={{ fontSize: "0.78rem", fontWeight: 600, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.04em" }}>
          Analyzed Documents ({history.length})
        </div>
        {history.length === 0 ? (
          <p style={{ margin: 0, fontSize: "0.82rem", color: "var(--text-muted)" }}>
            Upload a PDF or DOCX to extract, analyze, and generate colored highlights.
          </p>
        ) : (
          <div style={{ display: "grid", gap: "0.45rem" }}>
            {history.map((d) => {
              const did = String(d.id);
              const active = result?.id === did;
              return (
                <div
                  key={did}
                  onClick={async () => {
                    const loaded = await getAnalyzedDocument(token, did);
                    setResult(loaded);
                    setSelectedHighlight(loaded.highlights[0] ?? null);
                  }}
                  style={{
                    padding: "0.6rem",
                    borderRadius: 8,
                    border: `1px solid ${active ? "var(--accent)" : "var(--border)"}`,
                    background: active ? "var(--accent-soft)" : "var(--surface-alt)",
                    cursor: "pointer",
                    display: "grid",
                    gap: "0.3rem",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 4 }}>
                    <strong style={{ fontSize: "0.82rem", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {String(d.filename)}
                    </strong>
                    <button
                      type="button"
                      onClick={async (e) => {
                        e.stopPropagation();
                        await deleteAnalyzedDocument(token, did);
                        if (result?.id === did) setResult(null);
                        await refreshHistory();
                      }}
                      style={{ background: "none", border: "none", color: "var(--text-muted)", cursor: "pointer", padding: 2 }}
                      aria-label="Delete analyzed document"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                  <StatusBadge status={String(d.overall_risk || "low")} />
                </div>
              );
            })}
          </div>
        )}
      </aside>

      {/* Main Workspace */}
      <div style={{ display: "grid", gap: "1rem" }}>
        <form onSubmit={handleAnalyze} className="nm-card" style={{ padding: "1.15rem", display: "grid", gap: "0.75rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <FileSearch size={18} color="var(--accent)" />
            <h3 style={{ margin: 0, fontSize: "1rem" }}>Upload &amp; Analyze Legal Document (PDF / DOCX / TXT)</h3>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.65rem" }}>
            <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                <FileUp size={14} /> Choose PDF, DOCX, or TXT file
              </span>
              <input type="file" accept=".pdf,.docx,.txt,.md" onChange={(e) => setDocFile(e.target.files?.[0] ?? null)} />
            </label>
            <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
              Document Title (if pasting text)
              <input value={filename} onChange={(e) => setFilename(e.target.value)} />
            </label>
          </div>
          <textarea
            rows={4}
            placeholder="Or paste full contract, notice, or policy text here..."
            value={pastedText}
            onChange={(e) => setPastedText(e.target.value)}
          />
          <div>
            <button type="submit" disabled={loading || (!docFile && pastedText.trim().length < 15)} className="nm-btn nm-btn-primary">
              <Sparkles size={15} /> {loading ? "Analyzing & Highlighting Document..." : "Analyze & Highlight Document"}
            </button>
          </div>
        </form>

        {result && (
          <div className="nm-card" style={{ padding: "1.2rem", display: "grid", gap: "1rem" }}>
            {/* Action Header */}
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.65rem", borderBottom: "1px solid var(--border)", paddingBottom: "0.85rem" }}>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
                  <h3 style={{ margin: 0 }}>{result.filename}</h3>
                  <StatusBadge status={result.analysis.overall_risk} />
                </div>
                <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                  {result.analysis.total_clauses} clauses · {result.highlights.length} highlighted spans
                </span>
              </div>
              <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap" }}>
                <button type="button" className="nm-btn nm-btn-primary" onClick={() => void handleDownload("highlighted", "pdf")}>
                  <Download size={14} /> Highlighted PDF
                </button>
                <button type="button" className="nm-btn nm-btn-secondary" onClick={() => void handleDownload("highlighted", "docx")}>
                  <Download size={14} /> Highlighted DOCX
                </button>
                <button type="button" className="nm-btn nm-btn-secondary" onClick={() => void handleDownload("highlighted", "html")}>
                  <Download size={14} /> Highlighted HTML
                </button>
                <button type="button" className="nm-btn nm-btn-secondary" onClick={() => void handleDownload("report", "pdf")}>
                  <Download size={14} /> Report PDF
                </button>
              </div>
            </div>

            {/* Preview & Analysis Tabs */}
            <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap" }}>
              {(
                [
                  ["highlighted", "Highlighted Document Preview"],
                  ["original", "Original Document Preview"],
                  ["summary", "Analysis Summary, Risks & Terms"],
                  ["compare", "Compare Versions"],
                ] as const
              ).map(([k, label]) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => setViewTab(k)}
                  className={`nm-btn ${viewTab === k ? "nm-btn-primary" : "nm-btn-secondary"}`}
                  style={{ padding: "0.4rem 0.8rem", fontSize: "0.82rem" }}
                >
                  {label}
                </button>
              ))}
            </div>

            {viewTab === "highlighted" && (
              <div style={{ display: "grid", gap: "0.9rem" }}>
                {/* 5-Color Interactive Legend */}
                <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap", padding: "0.65rem", borderRadius: 8, background: "var(--surface-alt)", border: "1px solid var(--border)" }}>
                  {(Object.keys(COLOR_META) as HighlightSpan["color"][]).map((c) => {
                    const meta = COLOR_META[c];
                    const active = enabledColors[c];
                    const count = result.analysis.highlight_counts?.[c] ?? 0;
                    return (
                      <button
                        key={c}
                        type="button"
                        onClick={() => setEnabledColors((prev) => ({ ...prev, [c]: !prev[c] }))}
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: 6,
                          padding: "0.3rem 0.65rem",
                          borderRadius: 999,
                          fontSize: "0.76rem",
                          fontWeight: 600,
                          cursor: "pointer",
                          background: active ? meta.bgVar : "var(--surface)",
                          color: "var(--text)",
                          border: `1px solid ${active ? meta.borderVar : "var(--border)"}`,
                          opacity: active ? 1 : 0.55,
                        }}
                      >
                        <span style={{ width: 9, height: 9, borderRadius: 2, background: meta.borderVar }} />
                        {meta.label} ({count})
                      </button>
                    );
                  })}
                </div>

                {/* Split Document Preview + Highlight Inspector */}
                <div style={{ display: "grid", gridTemplateColumns: "1fr minmax(240px, 300px)", gap: "1rem", alignItems: "start" }}>
                  <div
                    style={{
                      padding: "1.4rem",
                      borderRadius: 10,
                      border: "1px solid var(--border)",
                      background: "var(--surface)",
                      maxHeight: "66vh",
                      overflowY: "auto",
                      lineHeight: 1.7,
                      fontSize: "0.9rem",
                    }}
                  >
                    {result.structured_blocks.map((blk) => {
                      const content = renderBlockWithHighlights(
                        result.original_text,
                        blk,
                        result.highlights,
                        enabledColors,
                        selectedHighlight?.id ?? null,
                        setSelectedHighlight
                      );
                      if (blk.kind === "heading") {
                        return (
                          <h4 key={blk.block_id} style={{ margin: "1rem 0 0.45rem", fontSize: "1rem" }}>
                            {content}
                          </h4>
                        );
                      }
                      if (blk.kind === "list_item") {
                        return (
                          <p key={blk.block_id} style={{ margin: "0.35rem 0 0.35rem 1.25rem" }}>
                            {content}
                          </p>
                        );
                      }
                      if (blk.kind === "page_break") {
                        return (
                          <div key={blk.block_id} style={{ margin: "1rem 0", borderTop: "1px dashed var(--border-strong)", paddingTop: "0.35rem", fontSize: "0.72rem", color: "var(--text-muted)" }}>
                            {blk.text}
                          </div>
                        );
                      }
                      return (
                        <p key={blk.block_id} style={{ margin: "0.55rem 0" }}>
                          {content}
                        </p>
                      );
                    })}
                  </div>

                  {/* Selected Highlight Inspector */}
                  <div className="nm-card" style={{ padding: "0.95rem", background: "var(--surface-alt)", display: "grid", gap: "0.65rem" }}>
                    <div style={{ fontSize: "0.75rem", fontWeight: 600, color: "var(--text-muted)", textTransform: "uppercase" }}>
                      Highlight Inspector
                    </div>
                    {selectedHighlight ? (
                      <>
                        <span
                          className="nm-badge"
                          style={{
                            width: "fit-content",
                            background: COLOR_META[selectedHighlight.color].bgVar,
                            color: "var(--text)",
                            borderColor: COLOR_META[selectedHighlight.color].borderVar,
                          }}
                        >
                          {selectedHighlight.category}
                        </span>
                        <strong style={{ fontSize: "0.9rem" }}>{selectedHighlight.title}</strong>
                        <p style={{ margin: 0, fontSize: "0.82rem", color: "var(--text-secondary)", lineHeight: 1.5 }}>
                          {selectedHighlight.explanation}
                        </p>
                        <div style={{ padding: "0.55rem 0.7rem", borderRadius: 8, background: "var(--surface)", border: "1px solid var(--border)", fontSize: "0.8rem" }}>
                          <strong>Recommendation:</strong> {selectedHighlight.recommendation}
                        </div>
                        <div style={{ fontSize: "0.76rem", color: "var(--text-muted)", fontStyle: "italic" }}>
                          &ldquo;{selectedHighlight.text.slice(0, 180)}&rdquo;
                        </div>
                      </>
                    ) : (
                      <p style={{ margin: 0, fontSize: "0.83rem", color: "var(--text-muted)" }}>
                        Click any colored highlight inside the document to inspect its risk rationale and recommended action.
                      </p>
                    )}
                  </div>
                </div>
              </div>
            )}

            {viewTab === "original" && (
              <div style={{ padding: "1.4rem", borderRadius: 10, border: "1px solid var(--border)", background: "var(--surface)", maxHeight: "66vh", overflowY: "auto", lineHeight: 1.7, fontSize: "0.9rem" }}>
                {result.structured_blocks.map((blk) => {
                  if (blk.kind === "heading") return <h4 key={blk.block_id} style={{ margin: "1rem 0 0.45rem" }}>{blk.text}</h4>;
                  if (blk.kind === "list_item") return <p key={blk.block_id} style={{ margin: "0.35rem 0 0.35rem 1.25rem" }}>{blk.text}</p>;
                  if (blk.kind === "page_break") return <hr key={blk.block_id} style={{ border: "none", borderTop: "1px dashed var(--border-strong)", margin: "1rem 0" }} />;
                  return <p key={blk.block_id} style={{ margin: "0.55rem 0" }}>{blk.text}</p>;
                })}
              </div>
            )}

            {viewTab === "summary" && (
              <div style={{ display: "grid", gap: "1rem" }}>
                <div style={{ padding: "0.95rem", borderRadius: 10, background: "var(--surface-alt)", border: "1px solid var(--border)" }}>
                  <h4 style={{ margin: "0 0 0.4rem" }}>Executive Summary</h4>
                  <p style={{ margin: 0, fontSize: "0.88rem", lineHeight: 1.6 }}>{result.analysis.summary}</p>
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "0.75rem" }}>
                  <div style={{ padding: "0.85rem", borderRadius: 8, border: "1px solid var(--border)" }}>
                    <h4 style={{ margin: "0 0 0.4rem", fontSize: "0.86rem" }}>Parties &amp; Courts</h4>
                    <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>
                      {[...result.analysis.parties, ...result.analysis.courts].join(", ") || "None extracted"}
                    </div>
                  </div>
                  <div style={{ padding: "0.85rem", borderRadius: 8, border: "1px solid var(--border)" }}>
                    <h4 style={{ margin: "0 0 0.4rem", fontSize: "0.86rem" }}>Dates &amp; Monetary Values</h4>
                    <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>
                      {[...result.analysis.dates, ...result.analysis.monetary_values].join(", ") || "None extracted"}
                    </div>
                  </div>
                  <div style={{ padding: "0.85rem", borderRadius: 8, border: "1px solid var(--border)" }}>
                    <h4 style={{ margin: "0 0 0.4rem", fontSize: "0.86rem" }}>Legal Provisions</h4>
                    <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>
                      {result.analysis.legal_provisions.join(", ") || "None explicitly cited"}
                    </div>
                  </div>
                </div>

                <div style={{ display: "grid", gap: "0.55rem" }}>
                  <h4 style={{ margin: 0 }}>Identified Risks &amp; Problematic Clauses</h4>
                  {result.analysis.risks.length === 0 ? (
                    <p style={{ margin: 0, fontSize: "0.84rem", color: "var(--text-muted)" }}>No major risk clauses flagged.</p>
                  ) : (
                    result.analysis.risks.map((r, i) => (
                      <div key={i} style={{ padding: "0.75rem", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface-alt)" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                          <strong style={{ fontSize: "0.86rem" }}>{r.title}</strong>
                          <StatusBadge status={r.severity} />
                        </div>
                        <p style={{ margin: "0.3rem 0 0", fontSize: "0.83rem", color: "var(--text-secondary)" }}>{r.explanation}</p>
                      </div>
                    ))
                  )}
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "0.85rem" }}>
                  <div style={{ padding: "0.85rem", borderRadius: 8, border: "1px solid var(--border)" }}>
                    <h4 style={{ margin: "0 0 0.45rem", fontSize: "0.88rem" }}>Missing or Ambiguous Info</h4>
                    <ul style={{ margin: 0, paddingLeft: "1.15rem", fontSize: "0.83rem", display: "grid", gap: "0.3rem" }}>
                      {result.analysis.missing_or_ambiguous.map((m, i) => <li key={i}>{m}</li>)}
                    </ul>
                  </div>
                  <div style={{ padding: "0.85rem", borderRadius: 8, border: "1px solid var(--border)" }}>
                    <h4 style={{ margin: "0 0 0.45rem", fontSize: "0.88rem" }}>Recommendations for Review</h4>
                    <ul style={{ margin: 0, paddingLeft: "1.15rem", fontSize: "0.83rem", display: "grid", gap: "0.3rem" }}>
                      {result.analysis.recommendations.map((rec, i) => <li key={i}>{rec}</li>)}
                    </ul>
                  </div>
                </div>

                {result.analysis.terminology.length > 0 && (
                  <div style={{ padding: "0.85rem", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface-alt)" }}>
                    <h4 style={{ margin: "0 0 0.5rem", fontSize: "0.88rem" }}>Legal Terminology Explained</h4>
                    <div style={{ display: "grid", gap: "0.4rem", fontSize: "0.83rem" }}>
                      {result.analysis.terminology.map((t, i) => (
                        <div key={i}>
                          <strong>{t.term}:</strong> {t.explanation}
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            {viewTab === "compare" && (
              <div style={{ display: "grid", gap: "0.75rem" }}>
                <textarea
                  rows={5}
                  placeholder="Paste a second/revised version of this contract to run semantic clause comparison..."
                  value={compareB}
                  onChange={(e) => setCompareB(e.target.value)}
                />
                <button
                  type="button"
                  className="nm-btn nm-btn-primary"
                  style={{ width: "fit-content" }}
                  onClick={async () => {
                    if (compareB.trim().length < 10) return;
                    const out = await compareDocuments(result.original_text, compareB);
                    setCompareOut(out);
                  }}
                >
                  <GitCompare size={15} /> Compare Against Current Document
                </button>
                {compareOut && (
                  <pre style={{ margin: 0, padding: "0.85rem", borderRadius: 8, background: "var(--surface-alt)", border: "1px solid var(--border)", overflowX: "auto", fontSize: "0.8rem" }}>
                    {JSON.stringify(compareOut, null, 2)}
                  </pre>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
