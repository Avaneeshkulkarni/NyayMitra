# NyayaMitra

**NyayaMitra** is an open-source, grounded Indian legal and government-scheme assistant built around a hybrid RAG pipeline exposed via an **MCP (Model Context Protocol)** server, a **FastAPI** backend, and a **Next.js** web UI.

> **Disclaimer:** *Informational only. Not legal advice.* NyayaMitra never issues verdicts or predicts case outcomes.

![NyayaMitra Demo](docs/demo/nyayamitra_demo.gif)

---

## How to Start the App Locally (Every Time)

Every time you want to run NyayaMitra on your Windows machine, open **two PowerShell terminals** inside the project folder (`NyayMitra`) and follow these steps:

### Step 1: Start the Backend API (Terminal 1)

```powershell
cd C:\Users\avane\OneDrive\Desktop\Projects\NyayMitra
.venv\Scripts\python.exe -m uvicorn api.main:app --reload --port 8000
```

Wait until you see: `Uvicorn running on http://127.0.0.1:8000`.
*(Verify health anytime at `http://localhost:8000/health` or API docs at `http://localhost:8000/docs`.)*

### Step 2: Start the Frontend UI (Terminal 2)

```powershell
cd C:\Users\avane\OneDrive\Desktop\Projects\NyayMitra\ui
npm run dev
```

Wait until you see: `Ready in ...` on `http://localhost:3000`.

### Step 3: Open the App in Your Browser

Open **[http://localhost:3000](http://localhost:3000)**, then **Sign Up** for a lawyer account (or **Sign In** with your existing credentials).

### Optional: Start the MCP Server (Terminal 3)

Only needed if you want to connect external MCP clients (e.g., Claude Desktop / Cursor) over HTTP:

```powershell
cd C:\Users\avane\OneDrive\Desktop\Projects\NyayMitra
.venv\Scripts\python.exe -m mcp_server.server --transport streamable-http --port 8001
```

### Stopping the App

Press **`Ctrl + C`** in each running terminal window.

> **First-time setup note:** If you ever set up on a fresh machine without `.venv`, `ui/node_modules`, or `nyayamitra.db`, run:
> 1. `uv sync --extra dev` and `uv pip install pymupdf python-docx`
> 2. Copy `.env.example` to `.env` and add your `GEMINI_API_KEY`
> 3. `cd ui; npm install`

---

## Key Capabilities

1. **Understand Indian Laws in Simple Language**: Search Central/State Acts (Constitution, BNS 2023, BNSS 2023, BSA 2023, DPDP Act 2023, CPA 2019, IT Act 2000, RTI Act 2005, Limitation Act 1963), map old IPC/CrPC/IEA sections to BNS/BNSS/BSA, and simplify legal text with readability scores.
2. **Case-Law Research & Citation Graph**: Search Supreme Court and High Court judgments (AWS Open Data registry), inspect structured summaries (facts, issues, ratio, holding, bench, statutes), find semantically similar precedents, and traverse `cites` / `follows` / `distinguishes` / `overruled` citation graphs.
3. **Government Scheme Discovery & Eligibility**: Match citizen profiles against central & state schemes (`myScheme.gov.in`) deterministically without logging personal data, and retrieve required documents + step-by-step application guides.
4. **Legal Document Analysis**: Extract legal entities (NER), classify contract clauses and score risk with Indian-law rationale, audit compliance (`DPDP Act`, `IT Act`, `CPA 2019`, `Labour Laws`), compute semantic diffs between document versions, and detect internal contradictions.
5. **Multilingual & Practical Citizen Utilities**: English, Hindi, and Marathi query detection & normalization; Limitation Act deadline calculator; Legal Notice, RTI, and Consumer Complaint template drafters; NALSA/SLSA/DLSA legal aid lookup; and post-generation citation/quote verification.

---

## Architecture

```mermaid
flowchart TD
    User["Citizen / Junior Lawyer / AI Agent"] --> UI["Next.js UI (:3000)"]
    User --> MCPClient["MCP Clients (stdio / streamable-http :8001)"]
    UI --> API["FastAPI Backend (:8000)\nPII-Safe Logging + Rate Limit"]
    MCPClient --> MCPSec["MCP API-Key Auth + Rate Limit"] --> MCP["MCPServer (22 Tools, 2 Resources, 3 Prompts)"]
    API --> Pipeline["NyayaMitra RAG & Semantic Layer"]
    MCP --> Pipeline
    Pipeline --> QueryProc["Lang Detect (EN/HI/MR) -> Rewriter (IPC->BNS) -> Intent Router"]
    QueryProc --> Hybrid["pgvector HNSW (BGE-M3) + Postgres tsvector -> RRF -> bge-reranker-v2-m3"]
    Hybrid --> Gate{"Confidence >= Threshold?"}
    Gate -- No --> Refuse["Refuse: Insufficient Information"]
    Gate -- Yes --> LLM["Delimiter-Isolated Prompt -> Gemini / Claude / OpenAI / Ollama"]
    LLM --> Verifier["Citation & Quote Verifier -> Grounded Answer + Source/Date + Disclaimer"]
    PG[("PostgreSQL 16 + pgvector")] --> Hybrid
    PG --> Verifier
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for detailed design decisions and trade-offs, and [docs/architecture_diagram.mmd](docs/architecture_diagram.mmd) for the standalone Mermaid source.

---

## Quickstart

### Option 1: Docker Compose (Recommended — Starts Everything with Sample Data)

```bash
cp .env.example .env
# Optionally set GEMINI_API_KEY (or configure Claude / OpenAI / Ollama)
docker compose up --build
```

Services started:
- **PostgreSQL 16 + pgvector**: `localhost:5432` (auto-migrated via `db/migrations/001_initial_schema.sql` and seeded via `seed-init`)
- **FastAPI Backend**: `http://localhost:8000` (`/health`, `/chat`, `/documents/analyze`, `/schemes/eligibility`)
- **MCP Streamable-HTTP Server**: `http://localhost:8001/mcp` (requires `X-API-Key` header matching `MCP_API_KEY`)
- **Next.js UI**: `http://localhost:3000`

### Option 2: Local Development (`uv` + Node.js)

```bash
# 1. Install Python dependencies (use --extra rag --extra llm for full BGE-M3 + PyMuPDF + LLM SDKs)
uv sync --extra dev

# 2. Run tests, lint, type-check, and 100-item evaluation gate
uv run ruff check .
uv run mypy config db ingestion rag mcp_server api eval tests
uv run pytest -v
uv run python -m eval.run_eval --check-baseline

# 3. Run interactive demo walkthrough
uv run python -m docs.demo.walkthrough

# 4. Run MCP server over stdio (for Claude Desktop / Cursor / Antigravity)
uv run python -m mcp_server.server --transport stdio

# 5. Start Next.js UI locally
cd ui && npm install && npm run dev
```

---

## MCP Server Reference

- **Tools (22)**:
  - *Statutes*: `search_statutes`, `get_section`, `compare_old_new_law`, `explain_in_simple_language`
  - *Case Law*: `find_case_law`, `summarize_judgment`, `find_similar_cases`, `build_citation_graph`
  - *Schemes*: `find_schemes`, `check_scheme_eligibility`, `get_application_steps`
  - *Document Analysis*: `analyze_contract`, `check_compliance`, `extract_entities`, `compare_documents`, `detect_contradictions`
  - *Utilities*: `calculate_limitation_period`, `draft_legal_notice`, `draft_rti_application`, `draft_consumer_complaint`, `find_legal_aid`, `verify_citation`
- **Resources**: `law://{act}/{section}`, `scheme://{scheme_id}`
- **Prompts**: `explain_my_rights`, `review_this_contract`, `am_i_eligible`

---

## Evaluation Ablation Results

Evaluated across all **100 Q&A pairs** in [`eval/dataset.yaml`](eval/dataset.yaml) (50 statute, 25 case law, 25 scheme) using deterministic offline embeddings/reranker and grounded extractive mock generation (`uv run python -m eval.ablation --write-readme`):

<!-- EVAL_RESULTS_START -->
| Configuration | Recall@5 | MRR | Citation Acc. | Faithfulness | Refusal Acc. | Latency (ms) | Cost/Query (USD) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fixed-size + Dense | 0.989 | 0.915 | 1.000 | 0.951 | 0.940 | 35.44 | $0.00000 |
| Structure-aware + Dense | 0.989 | 0.910 | 1.000 | 0.943 | 0.890 | 50.24 | $0.00000 |
| Structure-aware + Hybrid (RRF) | 1.000 | 0.965 | 1.000 | 0.962 | 0.910 | 105.63 | $0.00000 |
| Structure-aware + Hybrid + Rerank | 1.000 | 0.989 | 1.000 | 0.962 | 0.920 | 97.67 | $0.00000 |
<!-- EVAL_RESULTS_END -->

---

## Limitations & Responsible Use

- **Informational Only**: NyayaMitra is an educational and research aid; it is **not** a substitute for a qualified advocate enrolled under the Advocates Act, 1961.
- **Corpus Coverage**: Default `docker-compose up` seeds a curated sample corpus (9 core Acts, 22 landmark Supreme Court judgments, 10 schemes). Full-scale production indexing requires running the India Code, AWS Open Data S3, and myScheme ingestion pipelines.
- **State Laws & Amendments**: Local municipal bye-laws, recent state amendments, and pending bills may not be reflected until re-ingested (`last_fetched` is always shown on every answer).
- **Offline CI Doubles**: CI runs deterministic feature-hash embeddings and lexical overlap reranking by default; deploy with `.[rag]` for `BAAI/bge-m3` and `BAAI/bge-reranker-v2-m3`.

---

## Data-Source Licensing

All sources are public and official Indian repositories tracked in [`sources.yaml`](sources.yaml) (India Code, AWS Open Data SC/HC Judgments, myScheme, data.gov.in GODL, optional Maharashtra GR). See [docs/licensing.md](docs/licensing.md) for full attribution and `robots.txt` compliance notes.
