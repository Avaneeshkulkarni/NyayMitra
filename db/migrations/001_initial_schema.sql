-- NyayaMitra Initial PostgreSQL + pgvector Schema
-- Enables vector similarity (HNSW), full-text search (GIN tsvector),
-- incremental content-hash ingestion tracking, structured schemes,
-- and case-law citation graph edges.

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Data Sources registry mirror
CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('statute', 'judgment', 'scheme', 'dataset', 'state_gr')),
    base_url TEXT NOT NULL,
    license_terms TEXT NOT NULL,
    last_fetched TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Documents manifest for idempotent & incremental re-indexing
CREATE TABLE IF NOT EXISTS documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    external_id TEXT NOT NULL,
    doc_type TEXT NOT NULL CHECK (doc_type IN ('statute', 'judgment', 'scheme', 'gr', 'dataset')),
    title TEXT NOT NULL,
    jurisdiction TEXT,
    language TEXT NOT NULL DEFAULT 'en',
    source_url TEXT,
    raw_file_path TEXT,
    content_hash TEXT NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    last_fetched TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (source_id, external_id)
);

CREATE INDEX IF NOT EXISTS idx_documents_doc_type ON documents(doc_type);
CREATE INDEX IF NOT EXISTS idx_documents_content_hash ON documents(content_hash);
CREATE INDEX IF NOT EXISTS idx_documents_metadata_gin ON documents USING GIN (metadata);

-- 3. Structure-aware chunks with dense BGE-M3 vectors + PostgreSQL full-text tsvector
CREATE TABLE IF NOT EXISTS chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    chunk_strategy TEXT NOT NULL DEFAULT 'structure_aware'
        CHECK (chunk_strategy IN ('structure_aware', 'fixed_size')),
    doc_type TEXT NOT NULL CHECK (doc_type IN ('statute', 'judgment', 'scheme', 'gr', 'dataset')),
    section_ref TEXT,
    citation_label TEXT NOT NULL,
    heading TEXT,
    content TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    embedding vector(1024),
    tsv tsvector GENERATED ALWAYS AS (
        to_tsvector('simple', coalesce(citation_label, '') || ' ' || coalesce(heading, '') || ' ' || content)
    ) STORED,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (document_id, chunk_strategy, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_chunks_document_id ON chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_chunks_doc_type ON chunks(doc_type);
CREATE INDEX IF NOT EXISTS idx_chunks_citation_label ON chunks(citation_label);
CREATE INDEX IF NOT EXISTS idx_chunks_section_ref ON chunks(section_ref);
CREATE INDEX IF NOT EXISTS idx_chunks_metadata_gin ON chunks USING GIN (metadata);
CREATE INDEX IF NOT EXISTS idx_chunks_tsv_gin ON chunks USING GIN (tsv);
CREATE INDEX IF NOT EXISTS idx_chunks_embedding_hnsw
    ON chunks USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- 4. Structured Government Schemes table for deterministic eligibility matching
CREATE TABLE IF NOT EXISTS schemes (
    id TEXT PRIMARY KEY,
    document_id UUID REFERENCES documents(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    ministry TEXT,
    state TEXT NOT NULL DEFAULT 'Central',
    category TEXT,
    language TEXT NOT NULL DEFAULT 'en',
    summary TEXT NOT NULL,
    eligibility_rules JSONB NOT NULL DEFAULT '{}'::jsonb,
    benefits JSONB NOT NULL DEFAULT '[]'::jsonb,
    documents_required JSONB NOT NULL DEFAULT '[]'::jsonb,
    application_steps JSONB NOT NULL DEFAULT '[]'::jsonb,
    official_url TEXT,
    last_fetched TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_schemes_state ON schemes(state);
CREATE INDEX IF NOT EXISTS idx_schemes_eligibility_gin ON schemes USING GIN (eligibility_rules);

-- 5. Case-law Citation Graph (edges between cases / statutes)
CREATE TABLE IF NOT EXISTS case_citations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_case_id TEXT NOT NULL,
    target_citation TEXT NOT NULL,
    target_case_id TEXT,
    relation TEXT NOT NULL DEFAULT 'cites'
        CHECK (relation IN ('cites', 'follows', 'distinguishes', 'overruled', 'affirms')),
    context_snippet TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (source_case_id, target_citation, relation)
);

CREATE INDEX IF NOT EXISTS idx_case_citations_source ON case_citations(source_case_id);
CREATE INDEX IF NOT EXISTS idx_case_citations_target ON case_citations(target_case_id);
CREATE INDEX IF NOT EXISTS idx_case_citations_target_cit ON case_citations(target_citation);
