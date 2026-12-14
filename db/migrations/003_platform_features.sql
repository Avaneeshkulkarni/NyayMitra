-- NyayaMitra Complete Legal Workflow Platform Schema Extension
-- Extends users (profile/preferences), matters (category, court, filing/hearing dates, notes),
-- matter_events (standalone schedule events, descriptions, reminders),
-- and adds contacts, chat_conversations, chat_messages, compliance_reports, analyzed_documents.

ALTER TABLE users ADD COLUMN IF NOT EXISTS phone TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS designation TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS years_experience INTEGER;
ALTER TABLE users ADD COLUMN IF NOT EXISTS specialization TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS office_address TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS bio TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_filename TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_path TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS preferences_json JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE users ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW();

ALTER TABLE matters ADD COLUMN IF NOT EXISTS category TEXT NOT NULL DEFAULT 'Civil';
ALTER TABLE matters ADD COLUMN IF NOT EXISTS case_type TEXT NOT NULL DEFAULT 'Litigation';
ALTER TABLE matters ADD COLUMN IF NOT EXISTS court_name TEXT NOT NULL DEFAULT '';
ALTER TABLE matters ADD COLUMN IF NOT EXISTS filing_date TEXT;
ALTER TABLE matters ADD COLUMN IF NOT EXISTS next_hearing_date TEXT;
ALTER TABLE matters ADD COLUMN IF NOT EXISTS client_email TEXT NOT NULL DEFAULT '';
ALTER TABLE matters ADD COLUMN IF NOT EXISTS client_phone TEXT NOT NULL DEFAULT '';
ALTER TABLE matters ADD COLUMN IF NOT EXISTS important_notes TEXT NOT NULL DEFAULT '';

ALTER TABLE matter_events ALTER COLUMN matter_id DROP NOT NULL;
ALTER TABLE matter_events DROP CONSTRAINT IF EXISTS matter_events_event_type_check;
ALTER TABLE matter_events ADD COLUMN IF NOT EXISTS owner_user_id UUID REFERENCES users(id) ON DELETE CASCADE;
ALTER TABLE matter_events ADD COLUMN IF NOT EXISTS end_date TIMESTAMPTZ;
ALTER TABLE matter_events ADD COLUMN IF NOT EXISTS description TEXT NOT NULL DEFAULT '';
ALTER TABLE matter_events ADD COLUMN IF NOT EXISTS meeting_link TEXT NOT NULL DEFAULT '';
ALTER TABLE matter_events ADD COLUMN IF NOT EXISTS reminder_minutes INTEGER NOT NULL DEFAULT 60;

CREATE TABLE IF NOT EXISTS contacts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    organization TEXT NOT NULL DEFAULT '',
    contact_type TEXT NOT NULL DEFAULT 'Client',
    associated_matter_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    notes TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_contacts_owner ON contacts(owner_user_id);

CREATE TABLE IF NOT EXISTS chat_conversations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL DEFAULT 'New Legal Consultation',
    doc_type_filter TEXT,
    language TEXT NOT NULL DEFAULT 'auto',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_chat_conv_owner ON chat_conversations(owner_user_id);

CREATE TABLE IF NOT EXISTS chat_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES chat_conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_chat_msg_conv ON chat_messages(conversation_id);

CREATE TABLE IF NOT EXISTS compliance_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    matter_id UUID REFERENCES matters(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'General Corporate',
    frameworks_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    business_context TEXT NOT NULL DEFAULT '',
    document_filename TEXT,
    document_excerpt TEXT NOT NULL DEFAULT '',
    overall_status TEXT NOT NULL DEFAULT 'Requires Further Review',
    summary TEXT NOT NULL DEFAULT '',
    findings_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_compliance_owner ON compliance_reports(owner_user_id);

CREATE TABLE IF NOT EXISTS analyzed_documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    matter_id UUID REFERENCES matters(id) ON DELETE SET NULL,
    filename TEXT NOT NULL,
    file_format TEXT NOT NULL DEFAULT 'txt',
    original_text TEXT NOT NULL,
    structured_blocks_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    highlights_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    analysis_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_analyzed_docs_owner ON analyzed_documents(owner_user_id);
