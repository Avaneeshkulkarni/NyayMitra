# NyayaMitra Architecture & Design Decisions

## 1. System Overview
NyayaMitra is an Indian legal and government-scheme assistant built around a **grounded hybrid RAG pipeline** and a **deterministic semantic analysis layer**, exposed simultaneously through an **MCP (`MCPServer`) interface** (`stdio` + `streamable-http`) and a **FastAPI + Next.js web application**.

Core non-negotiables:
- Every legal or scheme claim is grounded in retrieved chunks with inline citations and source/date attribution.
- The system **never issues verdicts or predicts case outcomes** and always surfaces `"Informational only. Not legal advice."`.
- Low retrieval confidence triggers explicit refusal (`"Insufficient information in the indexed sources..."`).

## 2. Key Design Decisions & Trade-offs

### 2.1 Unified PostgreSQL + `pgvector` Storage
Instead of splitting vectors (e.g., Qdrant), full-text search (Elasticsearch), relational metadata (Postgres), and citation edges (Neo4j) across separate infrastructure, NyayaMitra consolidates all five into **PostgreSQL 16 + `pgvector`**:
- `chunks.embedding` (`vector(1024)` with HNSW cosine index) handles dense semantic retrieval (`BAAI/bge-m3`).
- `chunks.tsv` (stored generated `tsvector` with GIN index) handles exact statutory section numbers, Hindi/Marathi terms, and case citations.
- `schemes` stores structured JSONB `eligibility_rules` for deterministic rule evaluation alongside semantic search.
- `case_citations` models directed precedent edges (`cites`, `follows`, `distinguishes`, `overruled`, `affirms`).
- **Trade-off**: Single-node transactional consistency and simple `docker-compose up` at the cost of horizontal sharding complexity beyond tens of millions of chunks (acceptable for Indian statutory/scheme/curated judgment corpora).

### 2.2 Structure-Aware Chunking vs Fixed-Size Chunking
- **Statutes** (`statute_chunker.py`): Split along Chapter -> Section -> Sub-section boundaries so `BNS 2023, Section 103` never bleeds into `Section 104`.
- **Judgments** (`judgment_chunker.py`): Split into `facts`, `issues`, `reasoning`, and `holding` while preserving bench, court, date, statutes cited, and topics on every chunk.
- **Schemes** (`scheme_chunker.py`): One cohesive record per scheme combining summary, eligibility rules, benefits, documents, and application steps.
- **Evidence**: Our 100-item ablation in `eval/ablation.py` verifies `Structure-aware + Hybrid + Rerank` achieves `1.000` Recall@5 and `0.989` MRR vs `0.989` Recall@5 / `0.915` MRR for `Fixed-size + Dense`.

### 2.3 Hybrid Retrieval (RRF) + Cross-Encoder Reranking
Dense embeddings (`BAAI/bge-m3`) excel on paraphrased citizen queries (including Hindi/Marathi), while lexical search (`tsvector`/BM25) catches exact section numbers (`Section 66C`, `Article 21`, `2024 INSC 113`). Fusing both via **Reciprocal Rank Fusion (RRF, k=60)** and reranking top candidates with `BAAI/bge-reranker-v2-m3` captures both exact identifiers and semantic intent while providing a calibrated confidence gate for refusals.

### 2.4 Post-Generation Citation & Quote Verification
Rather than trusting LLM citations blindly, `CitationVerifier` validates every generated response against two checks:
1. Every cited `[Act, Section]` or `[Case Citation]` resolves to a real entry in the indexed `chunks` table (never conflating year numbers with section numbers).
2. Every verbatim quote (`"..."`) appears in the retrieved context passed to the LLM.
Unverified citations or mismatched quotes are explicitly flagged.

### 2.5 Security, Prompt-Injection Defence & Zero-PII Logging
- **Untrusted Data Isolation**: Retrieved text and user-uploaded contracts are sanitized and wrapped inside `<retrieved_context>` / `<untrusted_document>` delimiters, neutralizing instruction-override attempts.
- **Zero-PII Logging & Observability**: `config/logging.py`, `api/middleware.py`, and `config/observability.py` redact Aadhaar, PAN, phone numbers, emails, and sensitive payload keys (`document`, `income`, `eligibility_input`) before log or OTel/Langfuse span emission. Uploaded contracts are analyzed purely in memory and never persisted.
- **Transport Hardening**: `streamable-http` MCP transport enforces timing-safe API-key authentication (`X-API-Key` / `Bearer`) and per-IP sliding-window rate limiting (`429`).

### 2.6 Provider-Agnostic LLM & Offline Testability
`BaseLLMClient` abstracts Gemini (default), Anthropic Claude, OpenAI, and local Ollama behind one interface, with deterministic offline embeddings/reranker/mock-LLM doubles so CI runs the full 100-item evaluation and regression gate reproducibly with zero external API flakiness.
