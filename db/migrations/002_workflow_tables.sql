-- NyayaMitra Workflow & RBAC Schema Extension
-- Adds verified lawyer onboarding, admin verification queue, automated case/matter hub,
-- documents, court calendar/events, tasks, timeline, and support tickets.

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'lawyer' CHECK (role IN ('lawyer', 'admin')),
    bar_council_id TEXT,
    state_bar_council TEXT,
    verification_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (verification_status IN ('pending', 'approved', 'rejected')),
    sanad_filename TEXT,
    sanad_path TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    verified_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS matters (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    case_number TEXT,
    source_channel TEXT NOT NULL DEFAULT 'manual'
        CHECK (source_channel IN ('manual', 'whatsapp', 'email')),
    confidentiality TEXT NOT NULL DEFAULT 'confidential'
        CHECK (confidentiality IN ('standard', 'confidential', 'privileged')),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('intake', 'active', 'pending_review', 'closed')),
    priority TEXT NOT NULL DEFAULT 'medium'
        CHECK (priority IN ('low', 'medium', 'high')),
    summary TEXT NOT NULL DEFAULT '',
    own_party TEXT NOT NULL DEFAULT '',
    opposition_party TEXT NOT NULL DEFAULT '',
    strategy_notes TEXT NOT NULL DEFAULT '',
    compliance_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_matters_owner ON matters(owner_user_id);

CREATE TABLE IF NOT EXISTS matter_documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    matter_id UUID NOT NULL REFERENCES matters(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    content_type TEXT NOT NULL DEFAULT 'text/plain',
    extracted_text TEXT NOT NULL DEFAULT '',
    analysis_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS matter_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    matter_id UUID NOT NULL REFERENCES matters(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    event_type TEXT NOT NULL DEFAULT 'hearing'
        CHECK (event_type IN ('hearing', 'deadline', 'client_meeting', 'filing')),
    event_date TIMESTAMPTZ NOT NULL,
    court_or_location TEXT NOT NULL DEFAULT '',
    reminder_sent BOOLEAN NOT NULL DEFAULT FALSE,
    auto_drafted_email TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS matter_tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    matter_id UUID NOT NULL REFERENCES matters(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    is_completed BOOLEAN NOT NULL DEFAULT FALSE,
    due_date TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS matter_timeline (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    matter_id UUID NOT NULL REFERENCES matters(id) ON DELETE CASCADE,
    event_title TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS support_tickets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    subject TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
