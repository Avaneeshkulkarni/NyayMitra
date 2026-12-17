"use client";

import { useEffect, useRef, useState } from "react";
import {
  Check,
  Copy,
  ExternalLink,
  MessageSquarePlus,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react";
import {
  createChatConversation,
  deleteChatConversation,
  getChatConversationDetail,
  getChatSuggestions,
  listChatConversations,
  streamChat,
  type CitationItem,
} from "../lib/api";

interface ChatMsg {
  id: string;
  role: "user" | "assistant";
  content: string;
  metadata?: {
    verification_mode?: string;
    retrieval_source?: string;
    detected_language?: string;
    intent?: string;
    citations?: CitationItem[];
    official_urls?: { title: string; url: string }[];
    latency_ms?: number;
  };
}

function stripTrailingFooter(raw: string): { body: string; disclaimerNote: string | null } {
  const idx = raw.lastIndexOf("\n---\n");
  if (idx === -1) return { body: raw, disclaimerNote: null };
  const tail = raw.slice(idx + 5).trim();
  const body = raw.slice(0, idx).trim();
  return { body, disclaimerNote: tail || null };
}

function renderInlineFormatted(text: string, keyPrefix: string): React.ReactNode[] {
  // Parse **bold**, *italic*, `code`, and [Citation] cleanly with zero raw asterisks
  const tokenRe = /(\*\*[^*]+\*\*|\*[^*\n]+\*|`[^`]+`|\[[^\[\]\n]{3,110}\])/g;
  const nodes: React.ReactNode[] = [];
  let lastIdx = 0;
  let match: RegExpExecArray | null;

  while ((match = tokenRe.exec(text)) !== null) {
    if (match.index > lastIdx) {
      nodes.push(text.slice(lastIdx, match.index));
    }
    const tok = match[0];
    const k = `${keyPrefix}-${match.index}`;
    if (tok.startsWith("**") && tok.endsWith("**")) {
      nodes.push(
        <strong key={k} style={{ fontWeight: 650, color: "var(--text)" }}>
          {tok.slice(2, -2)}
        </strong>
      );
    } else if (tok.startsWith("*") && tok.endsWith("*")) {
      nodes.push(<em key={k}>{tok.slice(1, -1)}</em>);
    } else if (tok.startsWith("`") && tok.endsWith("`")) {
      nodes.push(
        <code
          key={k}
          style={{
            padding: "1px 5px",
            borderRadius: 4,
            background: "var(--surface)",
            border: "1px solid var(--border)",
            fontSize: "0.84em",
          }}
        >
          {tok.slice(1, -1)}
        </code>
      );
    } else if (tok.startsWith("[") && tok.endsWith("]")) {
      nodes.push(
        <span
          key={k}
          style={{
            display: "inline-block",
            padding: "0px 6px",
            margin: "0 2px",
            borderRadius: 5,
            background: "var(--accent-soft)",
            color: "var(--accent)",
            border: "1px solid var(--info-border)",
            fontSize: "0.82em",
            fontWeight: 600,
          }}
        >
          {tok.slice(1, -1)}
        </span>
      );
    }
    lastIdx = match.index + tok.length;
  }
  if (lastIdx < text.length) {
    nodes.push(text.slice(lastIdx));
  }
  return nodes;
}

function FormattedLegalText({ raw }: { raw: string }) {
  const { body, disclaimerNote } = stripTrailingFooter(raw);
  const lines = body.replace(/\r\n/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i].trim();
    if (!line) {
      i++;
      continue;
    }

    if (line === "---" || line === "***") {
      blocks.push(<hr key={`hr-${i}`} style={{ border: "none", borderTop: "1px solid var(--border)", margin: "0.4rem 0" }} />);
      i++;
      continue;
    }

    const headingMatch = /^(#{1,4})\s+(.+)$/.exec(line);
    if (headingMatch) {
      blocks.push(
        <h4 key={`h-${i}`} style={{ margin: "0.45rem 0 0.15rem", fontSize: "0.95rem", fontWeight: 700, color: "var(--text)" }}>
          {renderInlineFormatted(headingMatch[2], `h-${i}`)}
        </h4>
      );
      i++;
      continue;
    }

    // Bullet list (* item or - item)
    if (/^[-*•]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^[-*•]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*•]\s+/, ""));
        i++;
      }
      blocks.push(
        <ul key={`ul-${i}`} style={{ margin: "0.2rem 0", paddingLeft: "1.25rem", display: "grid", gap: "0.35rem" }}>
          {items.map((it, idx) => (
            <li key={idx} style={{ lineHeight: 1.6 }}>
              {renderInlineFormatted(it, `uli-${i}-${idx}`)}
            </li>
          ))}
        </ul>
      );
      continue;
    }

    // Numbered list (1. item)
    if (/^\d+[.)]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\d+[.)]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+[.)]\s+/, ""));
        i++;
      }
      blocks.push(
        <ol key={`ol-${i}`} style={{ margin: "0.2rem 0", paddingLeft: "1.3rem", display: "grid", gap: "0.35rem" }}>
          {items.map((it, idx) => (
            <li key={idx} style={{ lineHeight: 1.6 }}>
              {renderInlineFormatted(it, `oli-${i}-${idx}`)}
            </li>
          ))}
        </ol>
      );
      continue;
    }

    // Blockquote (> quote)
    if (line.startsWith(">")) {
      blocks.push(
        <blockquote
          key={`bq-${i}`}
          style={{
            margin: "0.25rem 0",
            padding: "0.45rem 0.75rem",
            borderLeft: "3px solid var(--accent)",
            background: "var(--surface)",
            borderRadius: "0 6px 6px 0",
            color: "var(--text-secondary)",
            fontSize: "0.86rem",
          }}
        >
          {renderInlineFormatted(line.replace(/^>\s*/, ""), `bq-${i}`)}
        </blockquote>
      );
      i++;
      continue;
    }

    // Normal paragraph
    blocks.push(
      <p key={`p-${i}`} style={{ margin: 0, lineHeight: 1.65 }}>
        {renderInlineFormatted(line, `p-${i}`)}
      </p>
    );
    i++;
  }

  return (
    <div style={{ display: "grid", gap: "0.55rem", fontSize: "0.9rem", color: "var(--text)" }}>
      {blocks}
      {disclaimerNote && (
        <div
          style={{
            marginTop: "0.25rem",
            paddingTop: "0.45rem",
            borderTop: "1px solid var(--border)",
            fontSize: "0.75rem",
            color: "var(--text-muted)",
            lineHeight: 1.45,
          }}
        >
          {disclaimerNote}
        </div>
      )}
    </div>
  );
}

interface Props {
  token: string;
  onToast: (type: "success" | "error" | "info", message: string) => void;
}

export function AssistantView({ token, onToast }: Props) {
  const [conversations, setConversations] = useState<Record<string, unknown>[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [query, setQuery] = useState("");
  const [docType, setDocType] = useState<"" | "statute" | "judgment" | "scheme">("");
  const [language, setLanguage] = useState<"auto" | "en" | "hi" | "mr">("auto");
  const [loading, setLoading] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  async function refreshConversations() {
    try {
      const res = await listChatConversations(token);
      setConversations(res.conversations);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    void refreshConversations();
    void (async () => {
      try {
        const s = await getChatSuggestions();
        setSuggestions(s.suggestions);
      } catch {
        // ignore
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  async function selectConversation(cid: string) {
    try {
      const data = await getChatConversationDetail(token, cid);
      setActiveConvId(cid);
      const msgs = ((data.messages as Record<string, unknown>[]) ?? []).map((m) => ({
        id: String(m.id),
        role: (m.role === "user" ? "user" : "assistant") as "user" | "assistant",
        content: String(m.content || ""),
        metadata: (m.metadata ?? {}) as ChatMsg["metadata"],
      }));
      setMessages(msgs);
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to load conversation");
    }
  }

  async function handleNewChat() {
    try {
      const res = await createChatConversation(token, "New Legal Consultation");
      const cid = String((res.conversation as Record<string, unknown>).id);
      setActiveConvId(cid);
      setMessages([]);
      await refreshConversations();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Could not start new chat");
    }
  }

  async function handleDeleteConv(cid: string) {
    try {
      await deleteChatConversation(token, cid);
      if (activeConvId === cid) {
        setActiveConvId(null);
        setMessages([]);
      }
      await refreshConversations();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to delete conversation");
    }
  }

  async function sendQuestion(textOverride?: string) {
    const q = (textOverride ?? query).trim();
    if (!q || loading) return;
    if (!textOverride) setQuery("");

    const tempUserId = `u-${Date.now()}`;
    const tempAssistantId = `a-${Date.now() + 1}`;
    const tempUserMsg: ChatMsg = { id: tempUserId, role: "user", content: q };
    const nextHistory = [...messages, tempUserMsg].map((m) => ({ role: m.role, content: m.content }));

    setMessages((prev) => [
      ...prev,
      tempUserMsg,
      { id: tempAssistantId, role: "assistant", content: "", metadata: {} },
    ]);
    setLoading(true);

    try {
      let convWasCreated = false;
      await streamChat(
        token,
        {
          query: q,
          conversation_id: activeConvId,
          doc_type: docType || null,
          language,
          history: nextHistory.slice(0, -1),
        },
        {
          onMeta: (meta) => {
            const newCid = meta.conversation_id ? String(meta.conversation_id) : null;
            if (!activeConvId && newCid) {
              setActiveConvId(newCid);
              convWasCreated = true;
            }
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId
                  ? {
                      ...m,
                      metadata: {
                        verification_mode: String(meta.verification_mode || "verified_sources"),
                        retrieval_source: String(meta.retrieval_source || "local_index"),
                        detected_language: String(meta.detected_language || "en"),
                        intent: String(meta.intent || "general"),
                        citations: (meta.citations as CitationItem[]) || [],
                        official_urls: (meta.official_urls as { title: string; url: string }[]) || [],
                      },
                    }
                  : m
              )
            );
          },
          onDelta: (deltaText) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId ? { ...m, content: m.content + deltaText } : m
              )
            );
          },
          onDone: (done) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId
                  ? {
                      ...m,
                      content: done.answer || m.content,
                      metadata: {
                        ...m.metadata,
                        latency_ms: done.latency_ms,
                      },
                    }
                  : m
              )
            );
          },
        }
      );
      if (convWasCreated) await refreshConversations();
    } catch (err) {
      const errMsg = err instanceof Error ? err.message : "Failed to reach AI Legal Assistant";
      onToast("error", errMsg);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === tempAssistantId
            ? {
                ...m,
                content: `Unable to process your request right now (${errMsg}). Please retry in a moment.`,
                metadata: { verification_mode: "out_of_scope" },
              }
            : m
        )
      );
    } finally {
      setLoading(false);
    }
  }

  async function copyAnswer(id: string, text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 1600);
    } catch {
      onToast("error", "Clipboard access unavailable");
    }
  }

  return (
    <div style={{ display: "grid", gridTemplateColumns: "minmax(220px, 260px) 1fr", gap: "1rem", alignItems: "start" }}>
      {/* Conversation History Sidebar */}
      <aside className="nm-card" style={{ padding: "0.85rem", display: "grid", gap: "0.75rem", maxHeight: "78vh", overflowY: "auto" }}>
        <button type="button" className="nm-btn nm-btn-primary" onClick={() => void handleNewChat()}>
          <MessageSquarePlus size={15} /> New Conversation
        </button>

        <div style={{ fontSize: "0.74rem", fontWeight: 600, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.04em" }}>
          Chat History
        </div>

        {conversations.length === 0 ? (
          <p style={{ margin: 0, fontSize: "0.8rem", color: "var(--text-muted)" }}>
            Your saved legal research conversations will appear here.
          </p>
        ) : (
          <div style={{ display: "grid", gap: "0.4rem" }}>
            {conversations.map((c) => {
              const cid = String(c.id);
              const active = cid === activeConvId;
              return (
                <div
                  key={cid}
                  onClick={() => void selectConversation(cid)}
                  style={{
                    padding: "0.55rem 0.65rem",
                    borderRadius: 8,
                    border: `1px solid ${active ? "var(--accent)" : "var(--border)"}`,
                    background: active ? "var(--accent-soft)" : "var(--surface-alt)",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: "0.4rem",
                    cursor: "pointer",
                  }}
                >
                  <span style={{ fontSize: "0.82rem", fontWeight: active ? 600 : 500, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {String(c.title)}
                  </span>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      void handleDeleteConv(cid);
                    }}
                    style={{ background: "none", border: "none", color: "var(--text-muted)", cursor: "pointer", padding: 2 }}
                    aria-label="Delete conversation"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </aside>

      {/* Main Conversational Interface */}
      <div className="nm-card" style={{ display: "flex", flexDirection: "column", minHeight: "76vh", maxHeight: "80vh" }}>
        {/* Filter Header */}
        <div style={{ padding: "0.8rem 1.1rem", borderBottom: "1px solid var(--border)", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <Sparkles size={17} color="var(--accent)" />
            <strong style={{ fontSize: "0.95rem" }}>NyayaMitra AI Legal Assistant</strong>
            <span style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>Gemini + Grounded RAG + MCP</span>
          </div>
          <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
            <select value={docType} onChange={(e) => setDocType(e.target.value as typeof docType)}>
              <option value="">All Sources (Auto Route)</option>
              <option value="statute">Statutes (India Code)</option>
              <option value="judgment">Case Law (SC / HC)</option>
              <option value="scheme">Government Schemes</option>
            </select>
            <select value={language} onChange={(e) => setLanguage(e.target.value as typeof language)}>
              <option value="auto">Auto Language</option>
              <option value="en">English</option>
              <option value="hi">Hindi (हिन्दी)</option>
              <option value="mr">Marathi (मराठी)</option>
            </select>
          </div>
        </div>

        {/* Messages Area */}
        <div style={{ flex: 1, overflowY: "auto", padding: "1.1rem", display: "grid", gap: "1rem", alignContent: "start" }}>
          {messages.length === 0 ? (
            <div style={{ display: "grid", gap: "1rem", padding: "1rem 0" }}>
              <div>
                <h3 style={{ margin: "0 0 0.3rem", fontSize: "1.05rem" }}>Ask an Indian Legal Question</h3>
                <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--text-muted)" }}>
                  Verified answers cite retrieved Indian Acts, sections, and Supreme Court/High Court judgments. When no indexed citation is available, general legal explanations are clearly labeled.
                </p>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: "0.6rem" }}>
                {suggestions.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => void sendQuestion(s)}
                    className="nm-btn nm-btn-secondary"
                    style={{ textAlign: "left", justifyContent: "flex-start", padding: "0.7rem 0.85rem", height: "auto", whiteSpace: "normal", lineHeight: 1.4, fontSize: "0.82rem" }}
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m) => {
              const isUser = m.role === "user";
              const mode = m.metadata?.verification_mode;
              const citations = m.metadata?.citations ?? [];
              const officialUrls = m.metadata?.official_urls ?? [];
              return (
                <div
                  key={m.id}
                  style={{
                    justifySelf: isUser ? "end" : "stretch",
                    maxWidth: isUser ? "80%" : "100%",
                    padding: "0.95rem 1.1rem",
                    borderRadius: 12,
                    background: isUser ? "var(--accent)" : "var(--surface-alt)",
                    color: isUser ? "var(--accent-text)" : "var(--text)",
                    border: isUser ? "none" : "1px solid var(--border)",
                    display: "grid",
                    gap: "0.65rem",
                  }}
                >
                  {!isUser && m.metadata?.verification_mode && (
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.4rem" }}>
                      <div style={{ display: "flex", alignItems: "center", gap: "0.45rem", flexWrap: "wrap" }}>
                        {mode === "verified_sources" ? (
                          <span className="nm-badge" style={{ background: "var(--ok-bg)", color: "var(--ok-text)", borderColor: "var(--ok-border)" }}>
                            <ShieldCheck size={12} /> Verified Legal Sources
                          </span>
                        ) : mode === "general_knowledge" ? (
                          <span className="nm-badge" style={{ background: "var(--warn-bg)", color: "var(--warn-text)", borderColor: "var(--warn-border)" }}>
                            <ShieldAlert size={12} /> General Legal Knowledge (Unverified)
                          </span>
                        ) : mode === "clarification_needed" ? (
                          <span className="nm-badge" style={{ background: "var(--info-bg)", color: "var(--info-text)", borderColor: "var(--info-border)" }}>
                            Clarification Needed
                          </span>
                        ) : (
                          <span className="nm-badge" style={{ background: "var(--surface)", color: "var(--text-muted)", borderColor: "var(--border)" }}>
                            Scope Notice
                          </span>
                        )}
                        {m.metadata?.latency_ms ? (
                          <span style={{ fontSize: "0.74rem", color: "var(--text-muted)" }}>
                            {(m.metadata.latency_ms / 1000).toFixed(2)}s
                          </span>
                        ) : null}
                      </div>

                      {m.content && (
                        <button
                          type="button"
                          className="nm-btn nm-btn-secondary"
                          style={{ padding: "0.24rem 0.55rem", fontSize: "0.74rem" }}
                          onClick={() => void copyAnswer(m.id, m.content)}
                        >
                          {copiedId === m.id ? <Check size={13} /> : <Copy size={13} />}
                          {copiedId === m.id ? "Copied" : "Copy"}
                        </button>
                      )}
                    </div>
                  )}

                  {isUser ? (
                    <div style={{ whiteSpace: "pre-wrap", fontSize: "0.9rem", lineHeight: 1.55 }}>{m.content}</div>
                  ) : m.content ? (
                    <FormattedLegalText raw={m.content} />
                  ) : (
                    <div style={{ display: "grid", gap: "0.45rem" }}>
                      <div className="nm-skeleton" style={{ height: 14, width: "40%" }} />
                      <div className="nm-skeleton" style={{ height: 14, width: "88%" }} />
                      <div className="nm-skeleton" style={{ height: 14, width: "65%" }} />
                    </div>
                  )}

                  {!isUser && officialUrls.length > 0 && (
                    <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap" }}>
                      {officialUrls.map((u, idx) => (
                        <a
                          key={idx}
                          href={u.url}
                          target="_blank"
                          rel="noreferrer"
                          className="nm-btn nm-btn-secondary"
                          style={{ padding: "0.28rem 0.6rem", fontSize: "0.76rem", color: "var(--accent)" }}
                        >
                          <ExternalLink size={12} /> {u.title}
                        </a>
                      ))}
                    </div>
                  )}

                  {!isUser && citations.length > 0 && (
                    <details>
                      <summary style={{ cursor: "pointer", fontSize: "0.8rem", fontWeight: 600, color: "var(--accent)" }}>
                        View {citations.length} Supporting Source Citation{citations.length > 1 ? "s" : ""}
                      </summary>
                      <div style={{ display: "grid", gap: "0.45rem", marginTop: "0.5rem" }}>
                        {citations.map((c, idx) => (
                          <div key={idx} style={{ padding: "0.6rem 0.75rem", borderRadius: 8, background: "var(--surface)", border: "1px solid var(--border)", fontSize: "0.8rem" }}>
                            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem" }}>
                              <strong>{c.citation}</strong>
                              <span style={{ fontSize: "0.74rem", color: "var(--text-muted)" }}>
                                {c.source}{c.last_updated ? ` · ${c.last_updated}` : ""}
                              </span>
                            </div>
                            <p style={{ margin: "0.3rem 0 0", color: "var(--text-secondary)", lineHeight: 1.45 }}>{c.excerpt}</p>
                            {c.url ? (
                              <a href={c.url} target="_blank" rel="noreferrer" style={{ display: "inline-flex", alignItems: "center", gap: 4, marginTop: 4, color: "var(--accent)", fontSize: "0.76rem" }}>
                                <ExternalLink size={11} /> Open Source Reference
                              </a>
                            ) : null}
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                </div>
              );
            })
          )}
          <div ref={bottomRef} />
        </div>

        {/* Input Form */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void sendQuestion();
          }}
          style={{ padding: "0.85rem 1rem", borderTop: "1px solid var(--border)", display: "flex", gap: "0.55rem", alignItems: "flex-end" }}
        >
          <textarea
            rows={2}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void sendQuestion();
              }
            }}
            placeholder="Ask a legal question or follow up on the current conversation (English, हिन्दी, मराठी)..."
            style={{ flex: 1, resize: "vertical" }}
          />
          <button type="submit" disabled={loading || !query.trim()} className="nm-btn nm-btn-primary" style={{ height: 42 }}>
            <Send size={15} /> {loading ? "Thinking..." : "Send"}
          </button>
        </form>
      </div>
    </div>
  );
}
