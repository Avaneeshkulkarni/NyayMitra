"use client";

import { useEffect, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Download,
  FileSearch,
  FileUp,
  GitCompare,
  Plus,
  Search,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import {
  analyzeRichDocument,
  compareDocuments,
  deleteAnalyzedDocument,
  downloadAnalyzedArtifact,
  getAnalyzedDocument,
  listAnalyzedDocuments,
  listMatters,
  type AnalyzedDocumentResult,
  type HighlightSpan,
  type LayoutBlock,
  type MatterRecord,
} from "../lib/api";
import { ConfirmDialog, EmptyState, StatusBadge } from "./AppUI";

const COLOR_META: Record<
  HighlightSpan["color"],
  { label: string; short: string; bgVar: string; borderVar: string }
> = {
  red: { label: "Critical Risks / Problematic", short: "Critical Risks", bgVar: "var(--hl-red-bg)", borderVar: "var(--hl-red-border)" },
  orange: { label: "Obligations / Concerning", short: "Obligations", bgVar: "var(--hl-orange-bg)", borderVar: "var(--hl-orange-border)" },
  yellow: { label: "Dates, Deadlines & Conditions", short: "Dates & Conditions", bgVar: "var(--hl-yellow-bg)", borderVar: "var(--hl-yellow-border)" },
  blue: { label: "Key Info, Parties & Statutes", short: "Parties & Statutes", bgVar: "var(--hl-blue-bg)", borderVar: "var(--hl-blue-border)" },
  green: { label: "Satisfactory / Balanced", short: "Satisfactory", bgVar: "var(--hl-green-bg)", borderVar: "var(--hl-green-border)" },
};

const SAMPLE_CONTRACT = `SERVICE & CONSULTING AGREEMENT

This Service Agreement is entered into on 15 January 2026 between Acme India Pvt. Ltd. and Priya Sharma ("Consultant").

1. Scope & Obligations: Consultant shall deliver quarterly software audits and maintain strict confidentiality of all proprietary records under the DPDP Act 2023.

2. Non-Compete: Consultant shall not work for any competing business anywhere in India for 2 years after termination of this Agreement.

3. Indemnity & Liability: Consultant shall indemnify Acme India Pvt. Ltd. for unlimited all losses whatsoever without cap, and Acme excludes all liability for payment delays.

4. Termination & Jurisdiction: Either party may terminate upon 30 days prior written notice, subject to Arbitration at Mumbai under Indian law.`;

function renderBlockWithHighlights(
  originalText: string,
  block: LayoutBlock,
  highlights: HighlightSpan[],
  enabledColors: Record<string, boolean>,
  activeHighlightId: string | null,
  searchTerm: string,
  onSelectHighlight: (h: HighlightSpan) => void
) {
  const bStart = block.start;
  const bEnd = block.end;
  let cursor = bStart;
  const nodes: React.ReactNode[] = [];
  const cleanSearch = searchTerm.trim().toLowerCase();

  function renderPlainSegment(txt: string, keyPrefix: string) {
    if (!cleanSearch || !txt.toLowerCase().includes(cleanSearch)) {
      return <span key={keyPrefix}>{txt}</span>;
    }
    const parts: React.ReactNode[] = [];
    let pos = 0;
    const low = txt.toLowerCase();
    while (pos < txt.length) {
      const idx = low.indexOf(cleanSearch, pos);
      if (idx === -1) {
        parts.push(<span key={`${keyPrefix}-${pos}`}>{txt.slice(pos)}</span>);
        break;
      }
      if (idx > pos) parts.push(<span key={`${keyPrefix}-${pos}`}>{txt.slice(pos, idx)}</span>);
      parts.push(
        <span
          key={`${keyPrefix}-m-${idx}`}
          style={{ background: "var(--accent-soft)", outline: "1px solid var(--accent)", borderRadius: 3 }}
        >
          {txt.slice(idx, idx + cleanSearch.length)}
        </span>
      );
      pos = idx + cleanSearch.length;
    }
    return <>{parts}</>;
  }

  for (const h of highlights) {
    if (!enabledColors[h.color]) continue;
    if (h.end <= bStart || h.start >= bEnd) continue;
    const hs = Math.max(bStart, h.start);
    const he = Math.min(bEnd, h.end);
    if (hs > cursor) {
      nodes.push(renderPlainSegment(originalText.slice(cursor, hs), `t-${cursor}`));
    }
    if (he > hs) {
      const meta = COLOR_META[h.color];
      const isSelected = activeHighlightId === h.id;
      nodes.push(
        <mark
          key={h.id}
          id={`hl-span-${h.id}`}
          onClick={() => onSelectHighlight(h)}
          title={`${h.title}: ${h.explanation}`}
          style={{
            background: meta.bgVar,
            color: "var(--text)",
            borderBottom: `2px solid ${meta.borderVar}`,
            outline: isSelected ? `2.5px solid ${meta.borderVar}` : "none",
            borderRadius: 4,
            padding: "1px 3px",
            cursor: "pointer",
            transition: "outline 0.12s ease",
          }}
        >
          {originalText.slice(hs, he)}
        </mark>
      );
    }
    cursor = Math.max(cursor, he);
  }
  if (cursor < bEnd) {
    nodes.push(renderPlainSegment(originalText.slice(cursor, bEnd), `t-${cursor}`));
  }
  return nodes;
}

interface Props {
  token: string;
  onToast: (type: "success" | "error" | "info", message: string) => void;
}

export function DocumentAnalyzerView({ token, onToast }: Props) {
  const [history, setHistory] = useState<Record<string, unknown>[]>([]);
  const [historySearch, setHistorySearch] = useState("");
  const [matters, setMatters] = useState<MatterRecord[]>([]);

  const [docFile, setDocFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [pastedText, setPastedText] = useState("");
  const [filename, setFilename] = useState("contract_review.txt");
  const [matterId, setMatterId] = useState("");
  const [loading, setLoading] = useState(false);
  const [showUploadForm, setShowUploadForm] = useState(true);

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
  const [inspectorTab, setInspectorTab] = useState<"detail" | "all">("detail");
  const [docSearch, setDocSearch] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<{ id: string; name: string } | null>(null);

  // Version comparison
  const [compareB, setCompareB] = useState("");
  const [compareOut, setCompareOut] = useState<Record<string, unknown> | null>(null);
  const [comparing, setComparing] = useState(false);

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
    void (async () => {
      try {
        const mRes = await listMatters(token);
        setMatters(mRes.matters);
      } catch {
        // ignore
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    setDragOver(false);
    const f = e.dataTransfer.files?.[0];
    if (f) {
      setDocFile(f);
      setFilename(f.name);
    }
  }

  function loadSampleContract() {
    setDocFile(null);
    setFilename("sample_service_agreement.txt");
    setPastedText(SAMPLE_CONTRACT);
    onToast("info", "Sample contract loaded. Click Analyze & Highlight Document.");
  }

  async function handleAnalyze(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    try {
      const fd = new FormData();
      if (docFile) fd.append("file", docFile);
      if (pastedText.trim()) fd.append("text_content", pastedText);
      fd.append("filename", docFile?.name || filename);
      if (matterId) fd.append("matter_id", matterId);
      fd.append("save_to_history", "true");

      const res = await analyzeRichDocument(token, fd);
      setResult(res);
      setSelectedHighlight(res.highlights[0] ?? null);
      setViewTab("highlighted");
      setShowUploadForm(false);
      onToast("success", "Document analyzed with 5-color visual highlights.");
      await refreshHistory();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Document analysis failed");
    } finally {
      setLoading(false);
    }
  }

  async function confirmDeleteDoc() {
    if (!deleteTarget) return;
    try {
      await deleteAnalyzedDocument(token, deleteTarget.id);
      if (result?.id === deleteTarget.id) {
        setResult(null);
        setShowUploadForm(true);
      }
      setDeleteTarget(null);
      await refreshHistory();
      onToast("success", "Analyzed document deleted.");
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Delete failed");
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

  function jumpToHighlight(h: HighlightSpan) {
    setSelectedHighlight(h);
    setEnabledColors((prev) => ({ ...prev, [h.color]: true }));
    const el = document.getElementById(`hl-span-${h.id}`);
    el?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  const visibleHighlights = (result?.highlights ?? []).filter((h) => enabledColors[h.color]);
  function stepHighlight(dir: -1 | 1) {
    if (visibleHighlights.length === 0) return;
    const idx = selectedHighlight
      ? visibleHighlights.findIndex((h) => h.id === selectedHighlight.id)
      : -1;
    const nextIdx =
      idx === -1
        ? 0
        : (idx + dir + visibleHighlights.length) % visibleHighlights.length;
    jumpToHighlight(visibleHighlights[nextIdx]);
  }

  const filteredHistory = history.filter((d) =>
    historySearch.trim()
      ? String(d.filename || "").toLowerCase().includes(historySearch.toLowerCase())
      : true
  );

  const compareSummary = (compareOut?.summary ?? null) as Record<string, number> | null;
  const compareDiffs = (compareOut?.diffs ?? []) as Record<string, unknown>[];

  return (
    <div style={{ display: "grid", gridTemplateColumns: "minmax(220px, 265px) 1fr", gap: "1rem", alignItems: "start" }}>
      {/* History Sidebar */}
      <aside className="nm-card" style={{ padding: "0.9rem", display: "grid", gap: "0.7rem", maxHeight: "82vh", overflowY: "auto" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <span style={{ fontSize: "0.76rem", fontWeight: 700, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.04em" }}>
            Documents ({history.length})
          </span>
          <button
            type="button"
            className="nm-btn nm-btn-primary"
            style={{ padding: "0.3rem 0.6rem", fontSize: "0.76rem" }}
            onClick={() => setShowUploadForm(true)}
          >
            <Plus size={13} /> Upload New
          </button>
        </div>

        {history.length > 0 && (
          <div style={{ position: "relative" }}>
            <input
              placeholder="Filter documents..."
              value={historySearch}
              onChange={(e) => setHistorySearch(e.target.value)}
              style={{ width: "100%", paddingLeft: "1.9rem", fontSize: "0.8rem" }}
            />
            <Search size={13} color="var(--text-muted)" style={{ position: "absolute", left: 10, top: "50%", transform: "translateY(-50%)" }} />
          </div>
        )}

        {filteredHistory.length === 0 ? (
          <p style={{ margin: 0, fontSize: "0.82rem", color: "var(--text-muted)", lineHeight: 1.45 }}>
            {history.length === 0
              ? "Upload a PDF, DOCX, or TXT contract to view 5-color risk highlights."
              : "No analyzed documents match your search."}
          </p>
        ) : (
          <div style={{ display: "grid", gap: "0.45rem" }}>
            {filteredHistory.map((d) => {
              const did = String(d.id);
              const active = result?.id === did;
              return (
                <div
                  key={did}
                  onClick={async () => {
                    const loaded = await getAnalyzedDocument(token, did);
                    setResult(loaded);
                    setSelectedHighlight(loaded.highlights[0] ?? null);
                    setShowUploadForm(false);
                  }}
                  style={{
                    padding: "0.6rem 0.65rem",
                    borderRadius: 9,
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
                      onClick={(e) => {
                        e.stopPropagation();
                        setDeleteTarget({ id: did, name: String(d.filename) });
                      }}
                      style={{ background: "none", border: "none", color: "var(--text-muted)", cursor: "pointer", padding: 2 }}
                      aria-label="Delete analyzed document"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <StatusBadge status={String(d.overall_risk || "low")} />
                    <span style={{ fontSize: "0.7rem", color: "var(--text-muted)" }}>
                      {String(d.file_format || "txt").toUpperCase()}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </aside>

      {/* Main Workspace */}
      <div style={{ display: "grid", gap: "1rem" }}>
        {!showUploadForm && result && (
          <div className="nm-card" style={{ padding: "0.75rem 1.1rem", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.85rem", color: "var(--text-secondary)" }}>
              <FileSearch size={17} color="var(--accent)" />
              <span>Previewing <strong>{result.filename}</strong> ({result.highlights.length} highlights)</span>
            </div>
            <button type="button" className="nm-btn nm-btn-primary" onClick={() => setShowUploadForm(true)}>
              <Plus size={14} /> Analyze Another Document
            </button>
          </div>
        )}

        {showUploadForm && (
          <form onSubmit={handleAnalyze} className="nm-card" style={{ padding: "1.25rem", display: "grid", gap: "0.9rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.6rem" }}>
              <div>
                <h2 style={{ margin: 0, fontSize: "1.08rem", display: "flex", alignItems: "center", gap: "0.45rem" }}>
                  <FileSearch size={19} color="var(--accent)" /> Intelligent Document Analyzer
                </h2>
                <p style={{ margin: "0.2rem 0 0", fontSize: "0.82rem", color: "var(--text-muted)" }}>
                  Extract structured layout from PDF/DOCX/TXT, detect risks &amp; clauses, and generate a 5-color highlighted document.
                </p>
              </div>
              <div style={{ display: "flex", gap: "0.45rem" }}>
                <button type="button" className="nm-btn nm-btn-secondary" onClick={loadSampleContract}>
                  <Sparkles size={14} /> Try Sample Contract
                </button>
                {result && (
                  <button type="button" className="nm-btn nm-btn-secondary" onClick={() => setShowUploadForm(false)}>
                    Back to Preview
                  </button>
                )}
              </div>
            </div>

            {/* Drag-and-drop file dropzone */}
            <label
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={handleDrop}
              style={{
                border: `2px dashed ${dragOver ? "var(--accent)" : "var(--border-strong)"}`,
                background: dragOver ? "var(--accent-soft)" : "var(--surface-alt)",
                borderRadius: 10,
                padding: "1.1rem",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                flexWrap: "wrap",
                gap: "0.75rem",
                cursor: "pointer",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "0.7rem" }}>
                <div style={{ width: 40, height: 40, borderRadius: 10, background: "var(--accent-soft)", color: "var(--accent)", display: "flex", alignItems: "center", justifyContent: "center" }}>
                  <FileUp size={18} />
                </div>
                <div>
                  <div style={{ fontSize: "0.88rem", fontWeight: 600 }}>
                    {docFile ? docFile.name : "Drag & drop or click to upload PDF, DOCX, or TXT"}
                  </div>
                  <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
                    {docFile ? `${Math.max(1, Math.round(docFile.size / 1024))} KB ready for extraction` : "Preserves original headings, clauses, and paragraph layout"}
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
                <span className="nm-btn nm-btn-secondary">Browse Document</span>
              )}
              <input
                type="file"
                accept=".pdf,.docx,.txt,.md"
                onChange={(e) => {
                  const f = e.target.files?.[0] ?? null;
                  setDocFile(f);
                  if (f) setFilename(f.name);
                }}
                style={{ display: "none" }}
              />
            </label>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.65rem" }}>
              <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
                Document Title
                <input value={filename} onChange={(e) => setFilename(e.target.value)} />
              </label>
              <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
                Link to Case (Optional)
                <select value={matterId} onChange={(e) => setMatterId(e.target.value)}>
                  <option value="">Standalone Analysis</option>
                  {matters.map((m) => (
                    <option key={m.id} value={m.id}>{m.title}</option>
                  ))}
                </select>
              </label>
            </div>

            <textarea
              rows={4}
              placeholder="Or paste full contract, notice, lease, or legal agreement text here..."
              value={pastedText}
              onChange={(e) => setPastedText(e.target.value)}
            />

            <div>
              <button type="submit" disabled={loading || (!docFile && pastedText.trim().length < 15)} className="nm-btn nm-btn-primary" style={{ padding: "0.6rem 1.25rem" }}>
                <Sparkles size={15} /> {loading ? "Extracting & Highlighting Document..." : "Analyze & Highlight Document"}
              </button>
            </div>
          </form>
        )}

        {loading && (
          <div className="nm-card" style={{ padding: "1.25rem", display: "grid", gap: "0.7rem" }}>
            <div className="nm-skeleton" style={{ height: 18, width: "45%" }} />
            <div className="nm-skeleton" style={{ height: 14, width: "85%" }} />
            <div className="nm-skeleton" style={{ height: 140, width: "100%" }} />
          </div>
        )}

        {!result && !loading && !showUploadForm && (
          <EmptyState
            icon={<FileSearch size={22} />}
            title="No analyzed document selected"
            description="Select a document from the left history or upload a new PDF/DOCX file."
            action={
              <button type="button" className="nm-btn nm-btn-primary" onClick={() => setShowUploadForm(true)}>
                <Plus size={14} /> Upload Document
              </button>
            }
          />
        )}

        {result && !loading && (
          <div className="nm-card" style={{ padding: "1.2rem", display: "grid", gap: "1rem" }}>
            {/* Action Header */}
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.65rem", borderBottom: "1px solid var(--border)", paddingBottom: "0.85rem" }}>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
                  <h3 style={{ margin: 0 }}>{result.filename}</h3>
                  <StatusBadge status={result.analysis.overall_risk} />
                </div>
                <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                  {result.analysis.total_clauses} clauses · {result.highlights.length} highlighted passages · {result.structured_blocks.length} layout sections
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
                  <Download size={14} /> HTML
                </button>
                <button type="button" className="nm-btn nm-btn-secondary" onClick={() => void handleDownload("report", "pdf")}>
                  <Download size={14} /> Report PDF
                </button>
                <button type="button" className="nm-btn nm-btn-secondary" onClick={() => void handleDownload("report", "md")}>
                  <Download size={14} /> Report MD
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
                  style={{ padding: "0.42rem 0.85rem", fontSize: "0.82rem" }}
                >
                  {label}
                </button>
              ))}
            </div>

            {viewTab === "highlighted" && (
              <div style={{ display: "grid", gap: "0.85rem" }}>
                {/* Legend + Search + Highlight Navigator */}
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.6rem", padding: "0.7rem", borderRadius: 9, background: "var(--surface-alt)", border: "1px solid var(--border)" }}>
                  <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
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
                            padding: "0.28rem 0.65rem",
                            borderRadius: 999,
                            fontSize: "0.75rem",
                            fontWeight: 600,
                            cursor: "pointer",
                            background: active ? meta.bgVar : "var(--surface)",
                            color: "var(--text)",
                            border: `1px solid ${active ? meta.borderVar : "var(--border)"}`,
                            opacity: active ? 1 : 0.5,
                          }}
                        >
                          <span style={{ width: 9, height: 9, borderRadius: 2, background: meta.borderVar }} />
                          {meta.short} ({count})
                        </button>
                      );
                    })}
                  </div>

                  <div style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}>
                    <div style={{ position: "relative" }}>
                      <input
                        placeholder="Find in text..."
                        value={docSearch}
                        onChange={(e) => setDocSearch(e.target.value)}
                        style={{ width: 155, paddingLeft: "1.8rem", paddingTop: "0.32rem", paddingBottom: "0.32rem", fontSize: "0.78rem" }}
                      />
                      <Search size={13} color="var(--text-muted)" style={{ position: "absolute", left: 8, top: "50%", transform: "translateY(-50%)" }} />
                    </div>
                    <button type="button" className="nm-btn nm-btn-secondary" style={{ padding: "0.32rem 0.5rem" }} onClick={() => stepHighlight(-1)} title="Previous highlight">
                      <ChevronLeft size={14} />
                    </button>
                    <button type="button" className="nm-btn nm-btn-secondary" style={{ padding: "0.32rem 0.5rem" }} onClick={() => stepHighlight(1)} title="Next highlight">
                      <ChevronRight size={14} />
                    </button>
                  </div>
                </div>

                {/* Split Document Preview + Dual-Tab Inspector */}
                <div style={{ display: "grid", gridTemplateColumns: "1fr minmax(260px, 320px)", gap: "1rem", alignItems: "start" }}>
                  <div
                    style={{
                      padding: "1.5rem",
                      borderRadius: 10,
                      border: "1px solid var(--border)",
                      background: "var(--surface)",
                      maxHeight: "66vh",
                      overflowY: "auto",
                      lineHeight: 1.75,
                      fontSize: "0.91rem",
                    }}
                  >
                    {result.structured_blocks.map((blk) => {
                      const content = renderBlockWithHighlights(
                        result.original_text,
                        blk,
                        result.highlights,
                        enabledColors,
                        selectedHighlight?.id ?? null,
                        docSearch,
                        (h) => {
                          setSelectedHighlight(h);
                          setInspectorTab("detail");
                        }
                      );
                      if (blk.kind === "heading") {
                        return (
                          <h4 key={blk.block_id} style={{ margin: "1rem 0 0.45rem", fontSize: "1.02rem" }}>
                            {content}
                          </h4>
                        );
                      }
                      if (blk.kind === "list_item") {
                        return (
                          <p key={blk.block_id} style={{ margin: "0.4rem 0 0.4rem 1.25rem" }}>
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
                        <p key={blk.block_id} style={{ margin: "0.6rem 0" }}>
                          {content}
                        </p>
                      );
                    })}
                  </div>

                  {/* Right Inspector with Selected Detail + All Highlights Index */}
                  <div className="nm-card" style={{ padding: "0.95rem", background: "var(--surface-alt)", display: "grid", gap: "0.75rem", maxHeight: "66vh", overflowY: "auto" }}>
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.35rem" }}>
                      <button
                        type="button"
                        onClick={() => setInspectorTab("detail")}
                        className={`nm-btn ${inspectorTab === "detail" ? "nm-btn-primary" : "nm-btn-secondary"}`}
                        style={{ padding: "0.35rem", fontSize: "0.76rem" }}
                      >
                        Inspector
                      </button>
                      <button
                        type="button"
                        onClick={() => setInspectorTab("all")}
                        className={`nm-btn ${inspectorTab === "all" ? "nm-btn-primary" : "nm-btn-secondary"}`}
                        style={{ padding: "0.35rem", fontSize: "0.76rem" }}
                      >
                        All Highlights ({visibleHighlights.length})
                      </button>
                    </div>

                    {inspectorTab === "detail" ? (
                      selectedHighlight ? (
                        <div style={{ display: "grid", gap: "0.6rem" }}>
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
                          <strong style={{ fontSize: "0.92rem" }}>{selectedHighlight.title}</strong>
                          <p style={{ margin: 0, fontSize: "0.82rem", color: "var(--text-secondary)", lineHeight: 1.5 }}>
                            {selectedHighlight.explanation}
                          </p>
                          <div style={{ padding: "0.6rem 0.75rem", borderRadius: 8, background: "var(--surface)", border: "1px solid var(--border)", fontSize: "0.8rem" }}>
                            <strong>Recommended Action:</strong> {selectedHighlight.recommendation}
                          </div>
                          <div style={{ fontSize: "0.76rem", color: "var(--text-muted)", fontStyle: "italic", borderLeft: `3px solid ${COLOR_META[selectedHighlight.color].borderVar}`, paddingLeft: "0.55rem" }}>
                            &ldquo;{selectedHighlight.text.slice(0, 200)}&rdquo;
                          </div>
                        </div>
                      ) : (
                        <p style={{ margin: 0, fontSize: "0.83rem", color: "var(--text-muted)" }}>
                          Click any colored passage in the document or switch to &ldquo;All Highlights&rdquo; to inspect risks and recommendations.
                        </p>
                      )
                    ) : (
                      <div style={{ display: "grid", gap: "0.45rem" }}>
                        {visibleHighlights.map((h) => {
                          const meta = COLOR_META[h.color];
                          const active = selectedHighlight?.id === h.id;
                          return (
                            <button
                              key={h.id}
                              type="button"
                              onClick={() => jumpToHighlight(h)}
                              style={{
                                textAlign: "left",
                                padding: "0.55rem 0.65rem",
                                borderRadius: 8,
                                border: `1px solid ${active ? meta.borderVar : "var(--border)"}`,
                                borderLeft: `4px solid ${meta.borderVar}`,
                                background: active ? meta.bgVar : "var(--surface)",
                                color: "var(--text)",
                                cursor: "pointer",
                                display: "grid",
                                gap: 2,
                              }}
                            >
                              <strong style={{ fontSize: "0.78rem" }}>{h.title}</strong>
                              <span style={{ fontSize: "0.73rem", color: "var(--text-muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                                {h.text}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}

            {viewTab === "original" && (
              <div style={{ padding: "1.5rem", borderRadius: 10, border: "1px solid var(--border)", background: "var(--surface)", maxHeight: "66vh", overflowY: "auto", lineHeight: 1.75, fontSize: "0.91rem" }}>
                {result.structured_blocks.map((blk) => {
                  if (blk.kind === "heading") return <h4 key={blk.block_id} style={{ margin: "1rem 0 0.45rem" }}>{blk.text}</h4>;
                  if (blk.kind === "list_item") return <p key={blk.block_id} style={{ margin: "0.4rem 0 0.4rem 1.25rem" }}>{blk.text}</p>;
                  if (blk.kind === "page_break") return <hr key={blk.block_id} style={{ border: "none", borderTop: "1px dashed var(--border-strong)", margin: "1rem 0" }} />;
                  return <p key={blk.block_id} style={{ margin: "0.6rem 0" }}>{blk.text}</p>;
                })}
              </div>
            )}

            {viewTab === "summary" && (
              <div style={{ display: "grid", gap: "1rem" }}>
                <div style={{ padding: "1rem", borderRadius: 10, background: "var(--surface-alt)", border: "1px solid var(--border)" }}>
                  <h4 style={{ margin: "0 0 0.4rem" }}>Executive Summary</h4>
                  <p style={{ margin: 0, fontSize: "0.88rem", lineHeight: 1.6 }}>{result.analysis.summary}</p>
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "0.75rem" }}>
                  {[
                    ["Parties & Courts", [...result.analysis.parties, ...result.analysis.courts]],
                    ["Dates & Monetary Values", [...result.analysis.dates, ...result.analysis.monetary_values]],
                    ["Legal Provisions Cited", result.analysis.legal_provisions],
                  ].map(([titleLbl, items]) => (
                    <div key={String(titleLbl)} style={{ padding: "0.85rem", borderRadius: 9, border: "1px solid var(--border)", background: "var(--surface-alt)" }}>
                      <h4 style={{ margin: "0 0 0.45rem", fontSize: "0.85rem" }}>{String(titleLbl)}</h4>
                      {(items as string[]).length === 0 ? (
                        <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>None extracted</span>
                      ) : (
                        <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap" }}>
                          {(items as string[]).map((it, idx) => (
                            <span key={idx} className="nm-badge" style={{ background: "var(--surface)", borderColor: "var(--border)", color: "var(--text-secondary)" }}>
                              {it}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>

                <div style={{ display: "grid", gap: "0.55rem" }}>
                  <h4 style={{ margin: 0 }}>Identified Risks &amp; Problematic Clauses ({result.analysis.risks.length})</h4>
                  {result.analysis.risks.length === 0 ? (
                    <p style={{ margin: 0, fontSize: "0.84rem", color: "var(--text-muted)" }}>No major risk clauses flagged.</p>
                  ) : (
                    result.analysis.risks.map((r, i) => (
                      <div key={i} style={{ padding: "0.8rem", borderRadius: 9, border: "1px solid var(--border)", background: "var(--surface-alt)" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                          <strong style={{ fontSize: "0.87rem" }}>{r.title}</strong>
                          <StatusBadge status={r.severity} />
                        </div>
                        <p style={{ margin: "0.35rem 0 0", fontSize: "0.83rem", color: "var(--text-secondary)", lineHeight: 1.5 }}>{r.explanation}</p>
                      </div>
                    ))
                  )}
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "0.85rem" }}>
                  <div style={{ padding: "0.9rem", borderRadius: 9, border: "1px solid var(--border)" }}>
                    <h4 style={{ margin: "0 0 0.45rem", fontSize: "0.88rem" }}>Missing or Ambiguous Info</h4>
                    <ul style={{ margin: 0, paddingLeft: "1.15rem", fontSize: "0.83rem", display: "grid", gap: "0.35rem" }}>
                      {result.analysis.missing_or_ambiguous.map((m, i) => <li key={i}>{m}</li>)}
                    </ul>
                  </div>
                  <div style={{ padding: "0.9rem", borderRadius: 9, border: "1px solid var(--border)" }}>
                    <h4 style={{ margin: "0 0 0.45rem", fontSize: "0.88rem" }}>Recommendations for Review</h4>
                    <ul style={{ margin: 0, paddingLeft: "1.15rem", fontSize: "0.83rem", display: "grid", gap: "0.35rem" }}>
                      {result.analysis.recommendations.map((rec, i) => <li key={i}>{rec}</li>)}
                    </ul>
                  </div>
                </div>

                {result.analysis.terminology.length > 0 && (
                  <div style={{ padding: "0.9rem", borderRadius: 9, border: "1px solid var(--border)", background: "var(--surface-alt)" }}>
                    <h4 style={{ margin: "0 0 0.55rem", fontSize: "0.88rem" }}>Legal Terminology Explained</h4>
                    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "0.55rem", fontSize: "0.82rem" }}>
                      {result.analysis.terminology.map((t, i) => (
                        <div key={i} style={{ padding: "0.6rem", borderRadius: 8, background: "var(--surface)", border: "1px solid var(--border)" }}>
                          <strong>{t.term}</strong>
                          <div style={{ color: "var(--text-secondary)", marginTop: 3, lineHeight: 1.45 }}>{t.explanation}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            {viewTab === "compare" && (
              <div style={{ display: "grid", gap: "0.85rem" }}>
                <textarea
                  rows={5}
                  placeholder="Paste a second or revised version of this contract to run semantic clause-by-clause comparison..."
                  value={compareB}
                  onChange={(e) => setCompareB(e.target.value)}
                />
                <div>
                  <button
                    type="button"
                    disabled={comparing || compareB.trim().length < 10}
                    className="nm-btn nm-btn-primary"
                    onClick={async () => {
                      setComparing(true);
                      try {
                        setCompareOut(await compareDocuments(result.original_text, compareB));
                      } catch (err) {
                        onToast("error", err instanceof Error ? err.message : "Comparison failed");
                      } finally {
                        setComparing(false);
                      }
                    }}
                  >
                    <GitCompare size={15} /> {comparing ? "Comparing Clauses..." : "Compare Against Current Document"}
                  </button>
                </div>

                {compareSummary && (
                  <div style={{ display: "grid", gap: "0.75rem" }}>
                    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))", gap: "0.55rem" }}>
                      {[
                        ["Modified", compareSummary.modified ?? 0],
                        ["Added in B", compareSummary.added ?? 0],
                        ["Removed in B", compareSummary.removed ?? 0],
                        ["Unchanged", compareSummary.unchanged ?? 0],
                      ].map(([lbl, cnt]) => (
                        <div key={String(lbl)} style={{ padding: "0.65rem", borderRadius: 8, background: "var(--surface-alt)", border: "1px solid var(--border)" }}>
                          <div style={{ fontSize: "0.74rem", color: "var(--text-muted)" }}>{String(lbl)}</div>
                          <div style={{ fontSize: "1.2rem", fontWeight: 700 }}>{String(cnt)}</div>
                        </div>
                      ))}
                    </div>

                    <div style={{ display: "grid", gap: "0.55rem" }}>
                      {compareDiffs.map((d, idx) => (
                        <div key={idx} style={{ padding: "0.8rem", borderRadius: 9, border: "1px solid var(--border)", background: "var(--surface-alt)", display: "grid", gap: "0.4rem" }}>
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                            <strong style={{ fontSize: "0.84rem" }}>
                              {String(d.clause_type || "clause").replace(/_/g, " ").toUpperCase()}
                            </strong>
                            <StatusBadge status={String(d.status || "modified")} />
                          </div>
                          {Array.isArray(d.changes) && d.changes.length > 0 && (
                            <div style={{ fontSize: "0.8rem", color: "var(--accent)", fontWeight: 500 }}>
                              {(d.changes as string[]).join(" · ")}
                            </div>
                          )}
                          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "0.55rem", fontSize: "0.79rem" }}>
                            {d.doc_a_excerpt ? (
                              <div style={{ padding: "0.5rem", borderRadius: 6, background: "var(--surface)", border: "1px solid var(--border)" }}>
                                <strong>Original:</strong> {String(d.doc_a_excerpt)}
                              </div>
                            ) : null}
                            {d.doc_b_excerpt ? (
                              <div style={{ padding: "0.5rem", borderRadius: 6, background: "var(--surface)", border: "1px solid var(--border)" }}>
                                <strong>Revised:</strong> {String(d.doc_b_excerpt)}
                              </div>
                            ) : null}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Analyzed Document"
        message={`Remove "${deleteTarget?.name || ""}" from your analyzed documents history?`}
        confirmLabel="Delete Document"
        onConfirm={() => void confirmDeleteDoc()}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
