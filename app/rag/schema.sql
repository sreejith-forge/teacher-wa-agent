CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS parents (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    wa_number   TEXT UNIQUE NOT NULL,
    full_name   TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS students (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name   TEXT NOT NULL,
    grade       TEXT NOT NULL,
    section     TEXT NOT NULL,
    parent_id   UUID NOT NULL REFERENCES parents(id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS homework_logs (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    grade       TEXT NOT NULL,
    section     TEXT NOT NULL,
    subject     TEXT NOT NULL,
    assigned_on DATE NOT NULL DEFAULT CURRENT_DATE,
    due_on      DATE,
    details     TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS absence_logs (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id  UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    absent_on   DATE NOT NULL,
    reason      TEXT,
    status      TEXT NOT NULL DEFAULT 'pending', -- pending | approved | noted
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- RAG Knowledge Base (chunks + embeddings for syllabus, policies, lesson plans)
CREATE TABLE IF NOT EXISTS knowledge_chunks (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_type TEXT NOT NULL,      -- syllabus | lesson_plan | policy | faq
    title       TEXT NOT NULL,
    grade       TEXT,               -- NULL if school-wide
    section     TEXT,
    content     TEXT NOT NULL,
    metadata    JSONB NOT NULL DEFAULT '{}'::jsonb,
    embedding   vector(1536),       -- Matches OpenAI text-embedding-3-small (adjust if using another model)
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- HNSW index for fast cosine similarity search
CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_embedding
    ON knowledge_chunks
    USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS idx_homework_grade_date
    ON homework_logs (grade, section, assigned_on DESC);

CREATE TABLE IF NOT EXISTS pending_approvals (
    id              TEXT PRIMARY KEY,               -- Short correlation ID, e.g. apr_8f3k2a
    inbound_msg_id  TEXT NOT NULL,
    parent_wa       TEXT NOT NULL,
    intent          TEXT NOT NULL,
    parent_text     TEXT NOT NULL,
    draft_reply     TEXT NOT NULL,
    final_reply     TEXT,
    status          TEXT NOT NULL DEFAULT 'pending', -- pending | approved | edited | rejected
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    decided_at      TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_pending_approvals_status
    ON pending_approvals (status, created_at DESC);
    