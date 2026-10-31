-- Personal Assistant Harness
-- Initial schema reference
-- PostgreSQL + pgvector
--
-- Implementation agent:
-- 1. convert this into the selected migration framework;
-- 2. select a supported UUID generation strategy;
-- 3. select the embedding model before adding VECTOR(N);
-- 4. add updated_at triggers/helpers as appropriate.

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE entities (
    id UUID PRIMARY KEY,
    entity_type TEXT NOT NULL,
    scope TEXT NOT NULL DEFAULT 'PERSONAL'
        CHECK (scope IN ('PERSONAL', 'WORK', 'SHARED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    archived_at TIMESTAMPTZ,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX idx_entities_type ON entities(entity_type);
CREATE INDEX idx_entities_scope ON entities(scope);

CREATE TABLE areas (
    id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE projects (
    id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE CASCADE,
    area_id UUID REFERENCES areas(id),
    parent_project_id UUID REFERENCES projects(id),
    title TEXT NOT NULL,
    description TEXT,
    desired_outcome TEXT,
    success_criteria TEXT,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    manual_priority INTEGER,
    start_date DATE,
    target_date DATE,
    completed_at TIMESTAMPTZ,
    summary TEXT
);

CREATE INDEX idx_projects_area ON projects(area_id);
CREATE INDEX idx_projects_status ON projects(status);

CREATE TABLE people (
    id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE CASCADE,
    display_name TEXT NOT NULL,
    organization TEXT,
    job_title TEXT,
    email TEXT,
    phone TEXT,
    notes TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE tasks (
    id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE CASCADE,
    project_id UUID REFERENCES projects(id),
    area_id UUID REFERENCES areas(id),
    parent_task_id UUID REFERENCES tasks(id),
    title TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'INBOX',
    start_after TIMESTAMPTZ,
    due_at TIMESTAMPTZ,
    scheduled_at TIMESTAMPTZ,
    estimated_minutes INTEGER CHECK (estimated_minutes IS NULL OR estimated_minutes >= 0),
    actual_minutes INTEGER CHECK (actual_minutes IS NULL OR actual_minutes >= 0),
    importance INTEGER NOT NULL DEFAULT 50 CHECK (importance BETWEEN 0 AND 100),
    urgency INTEGER NOT NULL DEFAULT 50 CHECK (urgency BETWEEN 0 AND 100),
    manual_priority INTEGER,
    energy_required TEXT,
    context TEXT,
    location TEXT,
    device TEXT,
    waiting_for_person_id UUID REFERENCES people(id),
    recurrence_rule TEXT,
    completed_at TIMESTAMPTZ,
    source TEXT,
    source_reference TEXT,
    ai_summary TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX idx_tasks_project ON tasks(project_id);
CREATE INDEX idx_tasks_area ON tasks(area_id);
CREATE INDEX idx_tasks_status ON tasks(status);
CREATE INDEX idx_tasks_due ON tasks(due_at);

CREATE TABLE task_dependencies (
    task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    depends_on_task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    dependency_type TEXT NOT NULL DEFAULT 'REQUIRES',
    PRIMARY KEY (task_id, depends_on_task_id),
    CHECK (task_id <> depends_on_task_id)
);

CREATE TABLE source_systems (
    id UUID PRIMARY KEY,
    key TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL
);

CREATE TABLE source_items (
    id UUID PRIMARY KEY,
    source_system_id UUID NOT NULL REFERENCES source_systems(id),
    external_id TEXT,
    external_url TEXT,
    title TEXT,
    source_created_at TIMESTAMPTZ,
    source_updated_at TIMESTAMPTZ,
    imported_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    checksum TEXT,
    raw_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    raw_object_key TEXT
);

CREATE UNIQUE INDEX idx_source_items_external
    ON source_items(source_system_id, external_id)
    WHERE external_id IS NOT NULL;

CREATE TABLE knowledge_documents (
    id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE CASCADE,
    title TEXT,
    document_type TEXT NOT NULL,
    content_markdown TEXT,
    content_text TEXT,
    summary TEXT,
    source_item_id UUID REFERENCES source_items(id),
    author TEXT,
    original_created_at TIMESTAMPTZ,
    captured_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    content_hash TEXT,
    language TEXT NOT NULL DEFAULT 'en',
    processing_status TEXT NOT NULL DEFAULT 'PENDING',
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

ALTER TABLE knowledge_documents
ADD COLUMN search_vector TSVECTOR
GENERATED ALWAYS AS (
    to_tsvector(
        'english',
        coalesce(title, '') || ' ' || coalesce(content_text, '')
    )
) STORED;

CREATE INDEX idx_knowledge_documents_search
    ON knowledge_documents USING GIN(search_vector);

CREATE INDEX idx_knowledge_documents_title_trgm
    ON knowledge_documents USING GIN(title gin_trgm_ops);

CREATE INDEX idx_knowledge_documents_source
    ON knowledge_documents(source_item_id);

CREATE TABLE knowledge_chunks (
    id UUID PRIMARY KEY,
    document_id UUID NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    heading TEXT,
    content TEXT NOT NULL,
    token_count INTEGER,
    start_offset INTEGER,
    end_offset INTEGER,
    chunking_version TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE(document_id, chunk_index)
);

-- Add after embedding model selection:
-- CREATE TABLE chunk_embeddings (
--     chunk_id UUID NOT NULL REFERENCES knowledge_chunks(id) ON DELETE CASCADE,
--     model TEXT NOT NULL,
--     embedding VECTOR(<DIMENSION>) NOT NULL,
--     created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
--     PRIMARY KEY (chunk_id, model)
-- );

CREATE TABLE tags (
    id UUID PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT
);

CREATE TABLE entity_tags (
    entity_id UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    tag_id UUID NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (entity_id, tag_id)
);

CREATE TABLE entity_relationships (
    id UUID PRIMARY KEY,
    from_entity_id UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    to_entity_id UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    relationship_type TEXT NOT NULL,
    confidence NUMERIC CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
    verification_state TEXT NOT NULL DEFAULT 'INFERRED'
        CHECK (verification_state IN ('EXPLICIT', 'VERIFIED', 'INFERRED')),
    created_by TEXT,
    source_entity_id UUID REFERENCES entities(id),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (from_entity_id <> to_entity_id)
);

CREATE INDEX idx_rel_from ON entity_relationships(from_entity_id);
CREATE INDEX idx_rel_to ON entity_relationships(to_entity_id);
CREATE INDEX idx_rel_type ON entity_relationships(relationship_type);

CREATE TABLE inbox_items (
    id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE CASCADE,
    captured_text TEXT,
    capture_type TEXT,
    source_item_id UUID REFERENCES source_items(id),
    status TEXT NOT NULL DEFAULT 'UNPROCESSED',
    suggested_type TEXT,
    suggested_confidence NUMERIC
        CHECK (suggested_confidence IS NULL OR
              (suggested_confidence >= 0 AND suggested_confidence <= 1)),
    processed_entity_id UUID REFERENCES entities(id),
    captured_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE ingestion_runs (
    id UUID PRIMARY KEY,
    source_system_id UUID REFERENCES source_systems(id),
    run_type TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    items_seen INTEGER NOT NULL DEFAULT 0,
    items_created INTEGER NOT NULL DEFAULT 0,
    items_updated INTEGER NOT NULL DEFAULT 0,
    items_skipped INTEGER NOT NULL DEFAULT 0,
    items_failed INTEGER NOT NULL DEFAULT 0,
    checkpoint JSONB,
    error TEXT
);

CREATE TABLE audit_events (
    id UUID PRIMARY KEY,
    entity_id UUID REFERENCES entities(id),
    actor_type TEXT NOT NULL,
    actor_id TEXT,
    action TEXT NOT NULL,
    before_state JSONB,
    after_state JSONB,
    reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_audit_entity_time
    ON audit_events(entity_id, created_at DESC);

-- Seed source systems during application migration using generated UUIDs:
-- manual, mem, web, filesystem
