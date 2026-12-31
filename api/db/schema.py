"""
SQLite schema definitions and migration support.

All tables use CREATE TABLE IF NOT EXISTS for idempotent schema creation.
A schema_version table tracks applied migrations for future upgrades.
"""

import logging
import sqlite3

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 36

SCHEMA_SQL = """
-- Schema versioning
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    applied_at TEXT DEFAULT (datetime('now'))
);

-- Core session metadata (replaces sessions-index.json + in-memory aggregation)
CREATE TABLE IF NOT EXISTS sessions (
    uuid TEXT PRIMARY KEY,
    slug TEXT,
    project_encoded_name TEXT NOT NULL,
    project_path TEXT,
    start_time TEXT,
    end_time TEXT,
    message_count INTEGER DEFAULT 0,
    duration_seconds REAL,
    input_tokens INTEGER DEFAULT 0,
    output_tokens INTEGER DEFAULT 0,
    cache_creation_tokens INTEGER DEFAULT 0,
    cache_read_tokens INTEGER DEFAULT 0,
    total_cost REAL DEFAULT 0,
    subagent_cost REAL DEFAULT 0,
    subagent_input_tokens INTEGER DEFAULT 0,
    subagent_output_tokens INTEGER DEFAULT 0,
    subagent_cache_read_tokens INTEGER DEFAULT 0,
    subagent_cache_creation_tokens INTEGER DEFAULT 0,
    initial_prompt TEXT,
    git_branch TEXT,
    models_used TEXT,
    session_titles TEXT,
    is_continuation_marker INTEGER DEFAULT 0,
    was_compacted INTEGER DEFAULT 0,
    compaction_count INTEGER DEFAULT 0,
    file_snapshot_count INTEGER DEFAULT 0,
    subagent_count INTEGER DEFAULT 0,
    jsonl_mtime REAL NOT NULL,
    jsonl_size INTEGER DEFAULT 0,
    session_source TEXT,
    source_encoded_name TEXT,
    -- Extra session root the JSONL was synced from; NULL = this machine
    source_root TEXT,
    -- When Karma last asked Haiku for a synced session's title; NULL = never
    title_attempted_at TEXT,
    -- How the session ended when the last turn was an API error: limit/refusal/api_error
    ended_by TEXT,
    ended_resets_at TEXT,
    limit_hit_count INTEGER DEFAULT 0,
    -- The name the session was given (its latest agent-name entry); NULL when it has none
    session_name TEXT,
    indexed_at TEXT DEFAULT (datetime('now')),
    -- Per-session flag set to 1 when a session needs the bg-shells/cron
    -- extraction pass (v13). Cleared by the indexer after processing.
    -- Avoids touching jsonl_mtime which other consumers depend on.
    needs_shell_cron_reindex INTEGER NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS idx_sessions_project ON sessions(project_encoded_name);
CREATE INDEX IF NOT EXISTS idx_sessions_start ON sessions(start_time DESC);
CREATE INDEX IF NOT EXISTS idx_sessions_slug ON sessions(slug);
CREATE INDEX IF NOT EXISTS idx_sessions_branch ON sessions(project_encoded_name, git_branch);
CREATE INDEX IF NOT EXISTS idx_sessions_mtime ON sessions(jsonl_mtime);
CREATE INDEX IF NOT EXISTS idx_sessions_session_name ON sessions(session_name);

-- Tool usage per session (denormalized for fast aggregation)
CREATE TABLE IF NOT EXISTS session_tools (
    session_uuid TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    count INTEGER DEFAULT 1,
    PRIMARY KEY (session_uuid, tool_name),
    FOREIGN KEY (session_uuid) REFERENCES sessions(uuid) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_tools_name ON session_tools(tool_name);

-- Skill usage per session
-- invocation_source: 'slash_command' (user typed /), 'skill_tool' (Claude auto-invoked), 'text_detection' (regex fallback)
CREATE TABLE IF NOT EXISTS session_skills (
    session_uuid TEXT NOT NULL,
    skill_name TEXT NOT NULL,
    invocation_source TEXT NOT NULL DEFAULT 'skill_tool',
    count INTEGER DEFAULT 1,
    PRIMARY KEY (session_uuid, skill_name, invocation_source),
    FOREIGN KEY (session_uuid) REFERENCES sessions(uuid) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_skills_name ON session_skills(skill_name);
CREATE INDEX IF NOT EXISTS idx_skills_source ON session_skills(invocation_source);

-- Command usage per session
-- invocation_source: 'slash_command' (user typed /), 'skill_tool' (Claude invoked), 'text_detection' (regex fallback)
CREATE TABLE IF NOT EXISTS session_commands (
    session_uuid TEXT NOT NULL,
    command_name TEXT NOT NULL,
    invocation_source TEXT NOT NULL DEFAULT 'slash_command',
    count INTEGER DEFAULT 1,
    PRIMARY KEY (session_uuid, command_name, invocation_source),
    FOREIGN KEY (session_uuid) REFERENCES sessions(uuid) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_commands_name ON session_commands(command_name);
CREATE INDEX IF NOT EXISTS idx_commands_source ON session_commands(invocation_source);

-- Subagent invocations (replaces AgentUsageIndex)
CREATE TABLE IF NOT EXISTS subagent_invocations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_uuid TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    subagent_type TEXT,
    input_tokens INTEGER DEFAULT 0,
    output_tokens INTEGER DEFAULT 0,
    cost_usd REAL DEFAULT 0,
    duration_seconds REAL DEFAULT 0,
    started_at TEXT,
    ended_by TEXT,
    ended_resets_at TEXT,
    limit_hit_count INTEGER DEFAULT 0,
    FOREIGN KEY (session_uuid) REFERENCES sessions(uuid) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_subagent_session ON subagent_invocations(session_uuid);
CREATE INDEX IF NOT EXISTS idx_subagent_type ON subagent_invocations(subagent_type);
CREATE INDEX IF NOT EXISTS idx_subagent_type_time ON subagent_invocations(subagent_type, started_at DESC);

-- Tool usage per subagent invocation
CREATE TABLE IF NOT EXISTS subagent_tools (
    invocation_id INTEGER NOT NULL,
    tool_name TEXT NOT NULL,
    count INTEGER DEFAULT 1,
    PRIMARY KEY (invocation_id, tool_name),
    FOREIGN KEY (invocation_id) REFERENCES subagent_invocations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_subagent_tools_invocation ON subagent_tools(invocation_id);

-- Skill usage per subagent invocation
CREATE TABLE IF NOT EXISTS subagent_skills (
    invocation_id INTEGER NOT NULL,
    skill_name TEXT NOT NULL,
    invocation_source TEXT NOT NULL DEFAULT 'skill_tool',
    count INTEGER DEFAULT 1,
    PRIMARY KEY (invocation_id, skill_name, invocation_source),
    FOREIGN KEY (invocation_id) REFERENCES subagent_invocations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_subagent_skills_invocation ON subagent_skills(invocation_id);
CREATE INDEX IF NOT EXISTS idx_subagent_skills_name ON subagent_skills(skill_name);

-- Command usage per subagent invocation
CREATE TABLE IF NOT EXISTS subagent_commands (
    invocation_id INTEGER NOT NULL,
    command_name TEXT NOT NULL,
    invocation_source TEXT NOT NULL DEFAULT 'slash_command',
    count INTEGER DEFAULT 1,
    PRIMARY KEY (invocation_id, command_name, invocation_source),
    FOREIGN KEY (invocation_id) REFERENCES subagent_invocations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_subagent_commands_invocation ON subagent_commands(invocation_id);
CREATE INDEX IF NOT EXISTS idx_subagent_commands_name ON subagent_commands(command_name);

-- Message UUID to session mapping (for fast continuation lookup)
CREATE TABLE IF NOT EXISTS message_uuids (
    message_uuid TEXT PRIMARY KEY,
    session_uuid TEXT NOT NULL,
    FOREIGN KEY (session_uuid) REFERENCES sessions(uuid) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_message_session ON message_uuids(session_uuid);

-- Session leaf_uuid references (for chain detection via leaf_uuid)
CREATE TABLE IF NOT EXISTS session_leaf_refs (
    session_uuid TEXT NOT NULL,
    leaf_uuid TEXT NOT NULL,
    PRIMARY KEY (session_uuid, leaf_uuid),
    FOREIGN KEY (session_uuid) REFERENCES sessions(uuid) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_leaf_refs_leaf ON session_leaf_refs(leaf_uuid);

-- Project summary (derived, for fast project listing)
CREATE TABLE IF NOT EXISTS projects (
    encoded_name TEXT PRIMARY KEY,
    project_path TEXT,
    slug TEXT,
    display_name TEXT,
    session_count INTEGER DEFAULT 0,
    last_activity TEXT,
    -- git_identity: canonical `owner/repo` lowercase, derived from
    -- `git -C project_path config --get remote.origin.url`. NULL when
    -- the project has no local git remote (sync-imported, never inited).
    -- Used by ticket queries to aggregate across encoded_names that
    -- represent the same logical repo (worktrees, subdir projects, etc.).
    git_identity TEXT,
    updated_at TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_projects_git_identity ON projects(git_identity);

CREATE UNIQUE INDEX IF NOT EXISTS idx_projects_slug ON projects(slug);
"""

# Ticket tables — extracted into a separate constant so they can be applied
# UNCONDITIONALLY at ensure_schema() time, regardless of the recorded
# SCHEMA_VERSION. This protects against cross-branch DB drift: if a karma
# DB has been used on a parallel branch whose linear SCHEMA_VERSION ran
# ahead of ours, the early-return version gate would otherwise skip our
# v11 migration block and leave us with no ticket tables. CREATE TABLE IF
# NOT EXISTS makes the unconditional run safe on every install path.
_TICKETS_SCHEMA_SQL = """
-- Ticket registry: de-duped per (provider, external_key).
-- Populated by the agent (via MCP) at slash-command link time, or empty
-- (URL-only) when the link comes from the branch-detect hook or dashboard.
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL CHECK (provider IN ('linear','jira','github')),
    external_key TEXT NOT NULL,
    url TEXT NOT NULL,
    title TEXT,
    status TEXT,
    metadata_json TEXT CHECK (metadata_json IS NULL OR length(metadata_json) <= 65536),
    metadata_updated_at TEXT,
    first_seen_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(provider, external_key)
);

CREATE INDEX IF NOT EXISTS idx_tickets_provider ON tickets(provider);

-- Many-to-many: a session can link to many tickets; a ticket can be linked
-- from many sessions. No FK on session_uuid because the branch-detect hook
-- writes at SessionStart, possibly before the JSONL indexer has created the
-- sessions row. Orphans are reaped periodically (see api/main.py lifespan).
CREATE TABLE IF NOT EXISTS session_tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_uuid TEXT NOT NULL,
    session_slug TEXT,
    ticket_id INTEGER NOT NULL,
    link_source TEXT NOT NULL CHECK (link_source IN ('branch','slash_command','dashboard')),
    linked_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (ticket_id) REFERENCES tickets(id) ON DELETE CASCADE,
    UNIQUE(session_uuid, ticket_id)
);

CREATE INDEX IF NOT EXISTS idx_session_tickets_session ON session_tickets(session_uuid);
CREATE INDEX IF NOT EXISTS idx_session_tickets_slug    ON session_tickets(session_slug);
CREATE INDEX IF NOT EXISTS idx_session_tickets_ticket  ON session_tickets(ticket_id);

-- Partial unique index dedupes links across resumed sessions (resumes share
-- a slug but get fresh UUIDs). Skipped when slug isn't known at write time;
-- per-UUID UNIQUE above is the fallback.
CREATE UNIQUE INDEX IF NOT EXISTS uniq_session_tickets_slug_ticket
    ON session_tickets(session_slug, ticket_id)
    WHERE session_slug IS NOT NULL;
"""

# Keep ticket tables in the canonical fresh-install schema too, so a
# brand-new DB still gets everything in one shot through SCHEMA_SQL.
SCHEMA_SQL = SCHEMA_SQL + _TICKETS_SCHEMA_SQL

# Background shells + cron tables (v13) — extracted into a separate constant
# so they can be applied UNCONDITIONALLY at ensure_schema() time, same
# cross-branch safety story as _TICKETS_SCHEMA_SQL above. All statements
# are CREATE … IF NOT EXISTS and therefore safe to re-run.
#
# Design notes:
#   - One row per logical entity (shell / cron job), keyed by tool_use_id
#     which is globally unique in Claude's JSONL.
#   - UPSERT (ON CONFLICT … DO UPDATE) is used in indexer writes — never
#     INSERT OR REPLACE — so the parent row's `id` is preserved and child
#     CASCADE deletes don't churn on re-index.
#   - cron_fires is intentionally absent: fire times are derived on read by
#     joining cron_jobs to message_uuids and assistant turn timestamps.
#     Avoids baking croniter's matching window into the DB.
_SHELLS_CRON_SCHEMA_SQL = """
-- Background shells: one row per spawned background Bash or Monitor process.
-- Reconstructed from JSONL by the indexer; represents immutable history.
CREATE TABLE IF NOT EXISTS background_shells (
    id                       INTEGER PRIMARY KEY AUTOINCREMENT,
    session_uuid             TEXT    NOT NULL,
    tool_use_id              TEXT    NOT NULL,
    shell_id                 TEXT,
    tool_name                TEXT    NOT NULL CHECK (tool_name IN ('Bash','Monitor','Manual')),
    command                  TEXT    NOT NULL,
    command_truncated        INTEGER NOT NULL DEFAULT 0 CHECK (command_truncated IN (0,1)),
    description              TEXT,
    is_persistent            INTEGER NOT NULL DEFAULT 0 CHECK (is_persistent IN (0,1)),
    timeout_ms               INTEGER,
    spawned_at               TEXT    NOT NULL,
    terminated_at            TEXT,
    terminated_by            TEXT    CHECK (terminated_by IN ('kill','natural','timeout','session_end')),
    exit_code                INTEGER,
    poll_count               INTEGER NOT NULL DEFAULT 0,
    total_output_bytes       INTEGER NOT NULL DEFAULT 0,
    last_output_at           TEXT,
    spawn_message_uuid       TEXT,
    output_file_path         TEXT,
    CHECK ((terminated_at IS NULL) = (terminated_by IS NULL)),
    FOREIGN KEY (session_uuid) REFERENCES sessions(uuid) ON DELETE CASCADE,
    -- No FK on spawn_message_uuid: it's a label, and session-level CASCADE
    -- already handles cleanup. Avoids coupling to message_uuids insert order.
    UNIQUE(tool_use_id)
);

CREATE INDEX IF NOT EXISTS idx_bg_shells_session
    ON background_shells(session_uuid, spawned_at DESC);
CREATE INDEX IF NOT EXISTS idx_bg_shells_shell_id
    ON background_shells(shell_id) WHERE shell_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_bg_shells_spawned
    ON background_shells(spawned_at DESC);

-- One row per BashOutput poll. Output excerpt stored inline (4KB); full
-- content remains in JSONL and is re-read on demand by router endpoints.
CREATE TABLE IF NOT EXISTS shell_polls (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    shell_row_id      INTEGER NOT NULL,
    polled_at         TEXT    NOT NULL,
    filter_pattern    TEXT,
    output_bytes      INTEGER NOT NULL DEFAULT 0,
    output_excerpt    TEXT,
    output_truncated  INTEGER NOT NULL DEFAULT 0 CHECK (output_truncated IN (0,1)),
    tool_use_id       TEXT    NOT NULL,
    FOREIGN KEY (shell_row_id) REFERENCES background_shells(id) ON DELETE CASCADE,
    UNIQUE(shell_row_id, tool_use_id)
);

CREATE INDEX IF NOT EXISTS idx_shell_polls_shell
    ON shell_polls(shell_row_id, polled_at DESC);

-- Cron jobs: one row per CronCreate tool_use. Reconstructed from JSONL.
-- deleted_at / deleted_via fold in CronDelete events; coherence CHECK
-- ensures the two NULL/non-NULL together.
CREATE TABLE IF NOT EXISTS cron_jobs (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    session_uuid        TEXT    NOT NULL,
    tool_use_id         TEXT    NOT NULL,
    cron_id             TEXT,
    cron_expression     TEXT    NOT NULL,
    prompt              TEXT    NOT NULL,
    recurring           INTEGER NOT NULL DEFAULT 0 CHECK (recurring IN (0,1)),
    created_at          TEXT    NOT NULL,
    deleted_at          TEXT,
    deleted_via         TEXT    CHECK (deleted_via IN ('CronDelete','session_end','expiry','unknown')),
    ttl_expires_at      TEXT    NOT NULL,
    create_message_uuid TEXT,
    CHECK ((deleted_at IS NULL) = (deleted_via IS NULL)),
    FOREIGN KEY (session_uuid) REFERENCES sessions(uuid) ON DELETE CASCADE,
    -- No FK on create_message_uuid: label-only; session CASCADE handles cleanup.
    UNIQUE(tool_use_id)
);

CREATE INDEX IF NOT EXISTS idx_cron_jobs_session
    ON cron_jobs(session_uuid, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_cron_jobs_cron_id
    ON cron_jobs(cron_id) WHERE cron_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_cron_jobs_active
    ON cron_jobs(ttl_expires_at) WHERE deleted_at IS NULL;

-- Cron live-state snapshots: optional, populated by cron_state_capture.py
-- hook on every CronCreate/CronDelete/CronList tool call. payload_json
-- holds the raw CronList result so the schema doesn't need to track
-- Claude's internal cron representation.
CREATE TABLE IF NOT EXISTS cron_state_snapshots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_uuid    TEXT    NOT NULL,
    captured_at     TEXT    NOT NULL,
    trigger_event   TEXT    NOT NULL CHECK (trigger_event IN ('CronCreate','CronDelete','CronList','session_start')),
    payload_json    TEXT    NOT NULL,
    FOREIGN KEY (session_uuid) REFERENCES sessions(uuid) ON DELETE CASCADE,
    UNIQUE(session_uuid, trigger_event, captured_at)
);

CREATE INDEX IF NOT EXISTS idx_cron_state_session
    ON cron_state_snapshots(session_uuid, captured_at DESC);
"""

# Append to canonical fresh-install schema.
SCHEMA_SQL = SCHEMA_SQL + _SHELLS_CRON_SCHEMA_SQL

# Per-session token usage in 15-minute buckets (main session plus subagents, merged).
_USAGE_BUCKETS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS session_usage_buckets (
    session_uuid TEXT NOT NULL,
    bucket_start INTEGER NOT NULL,      -- UTC epoch seconds, multiple of 900
    model TEXT NOT NULL,                -- '' when the response had no model
    input_tokens INTEGER NOT NULL DEFAULT 0,          -- uncached input only
    output_tokens INTEGER NOT NULL DEFAULT 0,
    cache_creation_tokens INTEGER NOT NULL DEFAULT 0,
    cache_read_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (session_uuid, bucket_start, model),
    FOREIGN KEY (session_uuid) REFERENCES sessions(uuid) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_usage_buckets_start ON session_usage_buckets(bucket_start);
"""

SCHEMA_SQL = SCHEMA_SQL + _USAGE_BUCKETS_SCHEMA_SQL

# FTS5 index over sessions and its sync triggers; also re-applied by _ensure_sessions_fts.
_SESSIONS_FTS_SQL = """
-- Full-text search (FTS5)
-- This is an external content FTS5 table (content=sessions) that mirrors the sessions table.
-- Triggers below keep it in sync with INSERT, UPDATE, DELETE operations on sessions.
-- If the FTS index becomes out of sync with the sessions table, rebuild with:
--   INSERT INTO sessions_fts(sessions_fts) VALUES('rebuild');
CREATE VIRTUAL TABLE IF NOT EXISTS sessions_fts USING fts5(
    uuid,
    slug,
    initial_prompt,
    session_titles,
    session_name,
    project_path,
    content=sessions,
    content_rowid=rowid
);

-- Triggers to keep FTS in sync with sessions table
CREATE TRIGGER IF NOT EXISTS sessions_fts_insert AFTER INSERT ON sessions BEGIN
    INSERT INTO sessions_fts(rowid, uuid, slug, initial_prompt, session_titles, session_name, project_path)
    VALUES (new.rowid, new.uuid, new.slug, new.initial_prompt, new.session_titles, new.session_name, new.project_path);
END;

CREATE TRIGGER IF NOT EXISTS sessions_fts_delete AFTER DELETE ON sessions BEGIN
    INSERT INTO sessions_fts(sessions_fts, rowid, uuid, slug, initial_prompt, session_titles, session_name, project_path)
    VALUES ('delete', old.rowid, old.uuid, old.slug, old.initial_prompt, old.session_titles, old.session_name, old.project_path);
END;

CREATE TRIGGER IF NOT EXISTS sessions_fts_update AFTER UPDATE ON sessions BEGIN
    INSERT INTO sessions_fts(sessions_fts, rowid, uuid, slug, initial_prompt, session_titles, session_name, project_path)
    VALUES ('delete', old.rowid, old.uuid, old.slug, old.initial_prompt, old.session_titles, old.session_name, old.project_path);
    INSERT INTO sessions_fts(rowid, uuid, slug, initial_prompt, session_titles, session_name, project_path)
    VALUES (new.rowid, new.uuid, new.slug, new.initial_prompt, new.session_titles, new.session_name, new.project_path);
END;
"""

SCHEMA_SQL = SCHEMA_SQL + _SESSIONS_FTS_SQL

# v29: key/value state of the index itself, e.g. the pricing fingerprint behind stored costs
_INDEX_META_SQL = """
CREATE TABLE IF NOT EXISTS index_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

SCHEMA_SQL = SCHEMA_SQL + _INDEX_META_SQL


def ensure_schema(conn: sqlite3.Connection) -> None:
    """
    Create tables and indexes if they don't exist.

    Idempotent — safe to call on every startup.
    """
    # Cross-branch safety: always run the ticket-tables block. If a karma
    # DB has a recorded SCHEMA_VERSION higher than ours (e.g., from a
    # parallel branch with more migrations), the early-return below would
    # otherwise skip our v11 work and leave ticket endpoints broken. The
    # CREATE TABLE IF NOT EXISTS statements make this a no-op when the
    # tables already exist.
    conn.executescript(_TICKETS_SCHEMA_SQL)

    # Same cross-branch guard for v13 bg-shells/cron tables. All statements
    # inside are CREATE … IF NOT EXISTS so re-running is a no-op. The
    # sessions.needs_shell_cron_reindex ALTER is handled separately in the
    # v13 incremental block below (ALTER is not idempotent).
    conn.executescript(_SHELLS_CRON_SCHEMA_SQL)

    # Same cross-branch guard for the v29 index_meta table.
    conn.executescript(_INDEX_META_SQL)

    # Same cross-branch guard for the usage buckets table (CREATE IF NOT EXISTS).
    buckets_existed = (
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='session_usage_buckets'"
        ).fetchone()
        is not None
    )
    conn.executescript(_USAGE_BUCKETS_SCHEMA_SQL)

    # Same cross-branch guard for sessions columns added after v19.
    columns_added = _ensure_session_columns(conn)
    # True once a guard below has nudged every session, so a later migration need not
    reindex_forced = False
    if _ensure_subagent_columns(conn) and not columns_added:
        # Existing subagent rows need the new values; the session columns did not nudge.
        conn.execute("UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1")
        conn.commit()
        reindex_forced = True

    # A freshly created buckets table is empty; re-index so it fills.
    if not buckets_existed and not columns_added and not reindex_forced:
        has_sessions = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sessions'"
        ).fetchone()
        if has_sessions:
            conn.execute("UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1")
            conn.commit()
            reindex_forced = True

    # Upgraded DBs can lose the sessions_fts triggers, which freezes search (issue #145).
    _ensure_sessions_fts(conn)

    # Check current version
    try:
        row = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()
        current_version = row[0] if row and row[0] else 0
    except sqlite3.OperationalError:
        # Table doesn't exist yet
        current_version = 0

    if current_version >= SCHEMA_VERSION:
        logger.debug("Schema is up to date (version %d)", current_version)
        return

    logger.info(
        "Applying schema version %d (current: %d)",
        SCHEMA_VERSION,
        current_version,
    )

    # Enable foreign keys
    conn.execute("PRAGMA foreign_keys=ON")

    if current_version == 0:
        # Fresh install: apply full schema
        conn.executescript(SCHEMA_SQL)
    else:
        # Incremental migrations
        if current_version < 2:
            logger.info("Migrating v1 → v2: adding subagent_tools table")
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS subagent_tools (
                    invocation_id INTEGER NOT NULL,
                    tool_name TEXT NOT NULL,
                    count INTEGER DEFAULT 1,
                    PRIMARY KEY (invocation_id, tool_name),
                    FOREIGN KEY (invocation_id) REFERENCES subagent_invocations(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_subagent_tools_invocation ON subagent_tools(invocation_id);
            """)

        if current_version < 3:
            logger.info("Migrating v2 → v3: adding message_uuids table")
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS message_uuids (
                    message_uuid TEXT PRIMARY KEY,
                    session_uuid TEXT NOT NULL,
                    FOREIGN KEY (session_uuid) REFERENCES sessions(uuid) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_message_session ON message_uuids(session_uuid);
            """)

        if current_version < 4:
            logger.info("Migrating v3 → v4: adding session_leaf_refs table")
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS session_leaf_refs (
                    session_uuid TEXT NOT NULL,
                    leaf_uuid TEXT NOT NULL,
                    PRIMARY KEY (session_uuid, leaf_uuid),
                    FOREIGN KEY (session_uuid) REFERENCES sessions(uuid) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_leaf_refs_leaf ON session_leaf_refs(leaf_uuid);
            """)

        if current_version < 5:
            logger.info("Migrating v4 → v5: adding message_uuid index for chain BFS joins")
            conn.executescript("""
                CREATE INDEX IF NOT EXISTS idx_message_uuid ON message_uuids(message_uuid);
            """)

        if current_version < 6:
            logger.info("Migrating v5 → v6: adding slug/display_name to projects")
            existing_cols = {r[1] for r in conn.execute("PRAGMA table_info(projects)").fetchall()}
            if "slug" not in existing_cols:
                conn.execute("ALTER TABLE projects ADD COLUMN slug TEXT")
            if "display_name" not in existing_cols:
                conn.execute("ALTER TABLE projects ADD COLUMN display_name TEXT")
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_projects_slug ON projects(slug)")

        if current_version < 7:
            logger.info("Migrating v6 → v7: worktree consolidation + session_source")
            existing_cols = {r[1] for r in conn.execute("PRAGMA table_info(sessions)").fetchall()}
            if "session_source" not in existing_cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN session_source TEXT")
            if "source_encoded_name" not in existing_cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN source_encoded_name TEXT")

            # Delete worktree sessions and projects (forces re-index under real project)
            conn.execute(
                "DELETE FROM sessions WHERE project_encoded_name LIKE '%claude-worktrees%'"
            )
            conn.execute("DELETE FROM projects WHERE encoded_name LIKE '%claude-worktrees%'")

        if current_version < 8:
            logger.info("Migrating v7 → v8: adding subagent_skills and subagent_commands tables")
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS subagent_skills (
                    invocation_id INTEGER NOT NULL,
                    skill_name TEXT NOT NULL,
                    count INTEGER DEFAULT 1,
                    PRIMARY KEY (invocation_id, skill_name),
                    FOREIGN KEY (invocation_id) REFERENCES subagent_invocations(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_subagent_skills_invocation ON subagent_skills(invocation_id);
                CREATE INDEX IF NOT EXISTS idx_subagent_skills_name ON subagent_skills(skill_name);

                CREATE TABLE IF NOT EXISTS subagent_commands (
                    invocation_id INTEGER NOT NULL,
                    command_name TEXT NOT NULL,
                    count INTEGER DEFAULT 1,
                    PRIMARY KEY (invocation_id, command_name),
                    FOREIGN KEY (invocation_id) REFERENCES subagent_invocations(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_subagent_commands_invocation ON subagent_commands(invocation_id);
                CREATE INDEX IF NOT EXISTS idx_subagent_commands_name ON subagent_commands(command_name);
            """)
            # Force re-index of subagent data so skills/commands get populated
            conn.execute("DELETE FROM subagent_tools")
            conn.execute("DELETE FROM subagent_invocations")
            # Nudge mtime so the indexer picks up sessions with subagents
            conn.execute(
                "UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1 WHERE subagent_count > 0"
            )

        if current_version < 9:
            logger.info(
                "Migrating → v9: invocation source tracking, plugin name normalization, "
                "worktree session resolution"
            )
            # Recreate skill/command tables with new PK that includes invocation_source.
            # SQLite doesn't support ALTER TABLE to change PK, so drop & recreate.
            conn.executescript("""
                DROP TABLE IF EXISTS session_skills;
                CREATE TABLE session_skills (
                    session_uuid TEXT NOT NULL,
                    skill_name TEXT NOT NULL,
                    invocation_source TEXT NOT NULL DEFAULT 'skill_tool',
                    count INTEGER DEFAULT 1,
                    PRIMARY KEY (session_uuid, skill_name, invocation_source),
                    FOREIGN KEY (session_uuid) REFERENCES sessions(uuid) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_skills_name ON session_skills(skill_name);
                CREATE INDEX IF NOT EXISTS idx_skills_source ON session_skills(invocation_source);

                DROP TABLE IF EXISTS session_commands;
                CREATE TABLE session_commands (
                    session_uuid TEXT NOT NULL,
                    command_name TEXT NOT NULL,
                    invocation_source TEXT NOT NULL DEFAULT 'slash_command',
                    count INTEGER DEFAULT 1,
                    PRIMARY KEY (session_uuid, command_name, invocation_source),
                    FOREIGN KEY (session_uuid) REFERENCES sessions(uuid) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_commands_name ON session_commands(command_name);
                CREATE INDEX IF NOT EXISTS idx_commands_source ON session_commands(invocation_source);

                DROP TABLE IF EXISTS subagent_skills;
                CREATE TABLE subagent_skills (
                    invocation_id INTEGER NOT NULL,
                    skill_name TEXT NOT NULL,
                    invocation_source TEXT NOT NULL DEFAULT 'skill_tool',
                    count INTEGER DEFAULT 1,
                    PRIMARY KEY (invocation_id, skill_name, invocation_source),
                    FOREIGN KEY (invocation_id) REFERENCES subagent_invocations(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_subagent_skills_invocation ON subagent_skills(invocation_id);
                CREATE INDEX IF NOT EXISTS idx_subagent_skills_name ON subagent_skills(skill_name);

                DROP TABLE IF EXISTS subagent_commands;
                CREATE TABLE subagent_commands (
                    invocation_id INTEGER NOT NULL,
                    command_name TEXT NOT NULL,
                    invocation_source TEXT NOT NULL DEFAULT 'slash_command',
                    count INTEGER DEFAULT 1,
                    PRIMARY KEY (invocation_id, command_name, invocation_source),
                    FOREIGN KEY (invocation_id) REFERENCES subagent_invocations(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_subagent_commands_invocation ON subagent_commands(invocation_id);
                CREATE INDEX IF NOT EXISTS idx_subagent_commands_name ON subagent_commands(command_name);
            """)

            # Delete worktree phantom sessions/projects so the indexer
            # re-resolves them under the correct real project.
            conn.execute("DELETE FROM sessions WHERE project_encoded_name LIKE '%--worktrees-%'")
            conn.execute("DELETE FROM projects WHERE encoded_name LIKE '%--worktrees-%'")
            conn.execute("DELETE FROM sessions WHERE project_encoded_name LIKE '%-.worktrees-%'")
            conn.execute("DELETE FROM projects WHERE encoded_name LIKE '%-.worktrees-%'")

            # Force full re-index of all sessions and subagent data
            conn.execute("DELETE FROM subagent_tools")
            conn.execute("DELETE FROM subagent_invocations")
            conn.execute("UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1")

        if current_version < 10:
            logger.info(
                "Migrating → v10: re-index skills for command_triggered invocation source"
            )
            # Clear skill/command tables so they get repopulated with new linkage logic
            conn.execute("DELETE FROM session_skills")
            conn.execute("DELETE FROM session_commands")
            conn.execute("DELETE FROM subagent_skills")
            conn.execute("DELETE FROM subagent_commands")
            # Nudge mtime to force re-index of all sessions
            conn.execute("UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1")

        if current_version < 11:
            logger.info("Migrating → v11: adding tickets + session_tickets tables")
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS tickets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    provider TEXT NOT NULL CHECK (provider IN ('linear','jira','github')),
                    external_key TEXT NOT NULL,
                    url TEXT NOT NULL,
                    title TEXT,
                    status TEXT,
                    metadata_json TEXT CHECK (metadata_json IS NULL OR length(metadata_json) <= 65536),
                    metadata_updated_at TEXT,
                    first_seen_at TEXT NOT NULL DEFAULT (datetime('now')),
                    UNIQUE(provider, external_key)
                );

                CREATE INDEX IF NOT EXISTS idx_tickets_provider ON tickets(provider);

                CREATE TABLE IF NOT EXISTS session_tickets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_uuid TEXT NOT NULL,
                    session_slug TEXT,
                    ticket_id INTEGER NOT NULL,
                    link_source TEXT NOT NULL CHECK (link_source IN ('branch','slash_command','dashboard')),
                    linked_at TEXT NOT NULL DEFAULT (datetime('now')),
                    FOREIGN KEY (ticket_id) REFERENCES tickets(id) ON DELETE CASCADE,
                    UNIQUE(session_uuid, ticket_id)
                );

                CREATE INDEX IF NOT EXISTS idx_session_tickets_session ON session_tickets(session_uuid);
                CREATE INDEX IF NOT EXISTS idx_session_tickets_slug    ON session_tickets(session_slug);
                CREATE INDEX IF NOT EXISTS idx_session_tickets_ticket  ON session_tickets(ticket_id);

                CREATE UNIQUE INDEX IF NOT EXISTS uniq_session_tickets_slug_ticket
                    ON session_tickets(session_slug, ticket_id)
                    WHERE session_slug IS NOT NULL;
            """)

        if current_version < 12:
            logger.info(
                "Migrating → v12: adding projects.git_identity for cross-encoded "
                "ticket aggregation"
            )
            # The minimum-fixture schema test (test_migration_from_v10) seeds
            # only schema_version and skips SCHEMA_SQL, so projects/sessions
            # may not exist. PRAGMA table_info returns 0 rows in that case
            # and we'd ALTER a missing table. Production always has both
            # tables — they're in SCHEMA_SQL since v1.
            projects_cols = {r[1] for r in conn.execute("PRAGMA table_info(projects)").fetchall()}
            if projects_cols:
                # Idempotent: some DBs already have the column from an
                # out-of-band ALTER on a parallel branch (e.g. the sync-v4
                # prototype worktree).
                if "git_identity" not in projects_cols:
                    conn.execute("ALTER TABLE projects ADD COLUMN git_identity TEXT")
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_projects_git_identity "
                    "ON projects(git_identity)"
                )
                # Nudge mtimes so the next periodic indexer pass re-runs
                # _update_project_summaries for every project and populates
                # the new column. Matches the v8/v9/v10 backfill pattern.
                # Gated by the same projects-table guard because if projects
                # doesn't exist, sessions doesn't either in the minimal fixture.
                conn.execute("UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1")

        if current_version < 13:
            logger.info(
                "Migrating → v13: bg-shells/cron tables + "
                "sessions.needs_shell_cron_reindex flag"
            )
            # The CREATE TABLE block for the new tables already ran in the
            # unconditional executescript() above, so we only need the ALTER
            # here. Guarded against the minimum-fixture case where sessions
            # may not exist (same pattern as v12).
            sessions_cols = {
                r[1] for r in conn.execute("PRAGMA table_info(sessions)").fetchall()
            }
            if sessions_cols and "needs_shell_cron_reindex" not in sessions_cols:
                # NOT NULL DEFAULT 1 flags every existing row for the bg-shells/
                # cron extraction pass. The indexer clears the flag after
                # processing each session, converging on idle without
                # blocking startup.
                conn.execute(
                    "ALTER TABLE sessions ADD COLUMN needs_shell_cron_reindex "
                    "INTEGER NOT NULL DEFAULT 1"
                )

        if current_version < 18:
            logger.info("Migrating → v18: add output_file_path to background_shells")
            cols = {r[1] for r in conn.execute("PRAGMA table_info(background_shells)").fetchall()}
            if "output_file_path" not in cols:
                conn.execute(
                    "ALTER TABLE background_shells ADD COLUMN output_file_path TEXT"
                )

        if current_version < 19:
            logger.info(
                "Migrating → v19: extend background_shells.tool_name CHECK to include 'Manual'"
            )
            # SQLite can't ALTER a CHECK constraint — must recreate the table.
            # Disable FK enforcement so the DROP isn't blocked by shell_polls.
            existing = {
                r[0] for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "background_shells" in existing:
                # PRAGMA foreign_keys is a no-op inside a transaction, so commit first.
                conn.commit()
                conn.execute("PRAGMA foreign_keys=OFF")
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS background_shells_v19 (
                        id                       INTEGER PRIMARY KEY AUTOINCREMENT,
                        session_uuid             TEXT    NOT NULL,
                        tool_use_id              TEXT    NOT NULL,
                        shell_id                 TEXT,
                        tool_name                TEXT    NOT NULL
                            CHECK (tool_name IN ('Bash','Monitor','Manual')),
                        command                  TEXT    NOT NULL,
                        command_truncated        INTEGER NOT NULL DEFAULT 0
                            CHECK (command_truncated IN (0,1)),
                        description              TEXT,
                        is_persistent            INTEGER NOT NULL DEFAULT 0
                            CHECK (is_persistent IN (0,1)),
                        timeout_ms               INTEGER,
                        spawned_at               TEXT    NOT NULL,
                        terminated_at            TEXT,
                        terminated_by            TEXT
                            CHECK (terminated_by IN ('kill','natural','timeout','session_end')),
                        exit_code                INTEGER,
                        poll_count               INTEGER NOT NULL DEFAULT 0,
                        total_output_bytes       INTEGER NOT NULL DEFAULT 0,
                        last_output_at           TEXT,
                        spawn_message_uuid       TEXT,
                        output_file_path         TEXT,
                        CHECK ((terminated_at IS NULL) = (terminated_by IS NULL)),
                        UNIQUE(tool_use_id)
                    )
                """)
                conn.execute(
                    "INSERT OR IGNORE INTO background_shells_v19 SELECT * FROM background_shells"
                )
                conn.execute("DROP TABLE background_shells")
                conn.execute(
                    "ALTER TABLE background_shells_v19 RENAME TO background_shells"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_bg_shells_session "
                    "ON background_shells(session_uuid, spawned_at DESC)"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_bg_shells_shell_id "
                    "ON background_shells(shell_id) WHERE shell_id IS NOT NULL"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_bg_shells_spawned "
                    "ON background_shells(spawned_at DESC)"
                )
                conn.commit()
                conn.execute("PRAGMA foreign_keys=ON")
            # Force reindex so manual shells get picked up.
            # Guard: minimal test fixtures may not have a sessions table.
            if "sessions" in existing:
                conn.execute("UPDATE sessions SET needs_shell_cron_reindex = 1")

        if current_version < 22:
            logger.info("Migrating → v22: remove orphaned child rows (issue #107)")
            _delete_orphan_rows(conn)

        if current_version < 23:
            logger.info(
                "Migrating → v23: re-index costs "
                "(per-response usage dedup, current pricing, active time)"
            )
            has_sessions = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sessions'"
            ).fetchone()
            # _ensure_session_columns already forced the reindex if it added a column needing one
            if has_sessions and not columns_added:
                conn.execute("UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1")

        if current_version < 24:
            logger.info(
                "Migrating → v24: re-index sessions whose initial prompt is a "
                "local-command preamble (/clear caveat, /model, ...)"
            )
            has_sessions = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sessions'"
            ).fetchone()
            if has_sessions and not columns_added:
                conn.execute(
                    "UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1 "
                    "WHERE initial_prompt LIKE '<local-command-%' "
                    "OR initial_prompt LIKE '<command-name>%'"
                )

        if current_version < 25:
            logger.info("Migrating → v25: restore background_shells → sessions FK (issue #132)")
            _restore_background_shells_fk(conn)

        if current_version < 26:
            logger.info(
                "Migrating → v26: re-index coordinator-spawned sessions whose initial "
                "prompt is the <wake> message instead of the spawn relay note"
            )
            has_sessions = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sessions'"
            ).fetchone()
            if has_sessions and not columns_added:
                conn.execute(
                    "UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1 "
                    "WHERE initial_prompt LIKE '<wake %'"
                )

        if current_version < 27:
            logger.info(
                "Migrating → v27: re-index sessions whose project_path differs from "
                "their project's (worktree sessions given a stray path)"
            )
            has_tables = conn.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table' "
                "AND name IN ('sessions', 'projects')"
            ).fetchone()[0]
            if has_tables == 2 and not columns_added:
                conn.execute(
                    "UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1 "
                    "WHERE project_path <> (SELECT p.project_path FROM projects p "
                    "WHERE p.encoded_name = sessions.project_encoded_name) COLLATE NOCASE"
                )

        if current_version < 28:
            logger.info(
                "Migrating → v28: re-index sessions whose project_path isn't their project "
                "dir's (v27 compared against a project path that could be stray too)"
            )
            has_sessions = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sessions'"
            ).fetchone()
            if has_sessions and not columns_added:
                from models.project import Project

                conn.create_function("encodes_to", 2, Project.encodes_to, deterministic=True)
                conn.execute(
                    "UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1 "
                    "WHERE project_path IS NOT NULL "
                    "AND NOT encodes_to(LOWER(project_path), LOWER(project_encoded_name))"
                )

        # v29: index_meta comes from the guard above; the first sync then re-prices every session

        if current_version < 30:
            # session_usage_buckets is created, and the re-index forced, above.
            logger.info("Migrating → v30: session_usage_buckets")

        # v31: ended_by / ended_resets_at / limit_hit_count come from the column guards above

        if current_version < 32:
            logger.info(
                "Migrating → v32: re-index sessions (user entries are classified by sender; "
                "message counts, initial prompts, skills and commands change)"
            )
            has_sessions = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sessions'"
            ).fetchone()
            if has_sessions and not columns_added and not reindex_forced:
                conn.execute("UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1")
                reindex_forced = True

        if current_version < 33:
            # sessions.session_name comes from the column guard above
            logger.info(
                "Migrating → v33: re-index sessions (named teammates get their real type, "
                "workflow agents are listed, session names are stored)"
            )
            has_sessions = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sessions'"
            ).fetchone()
            if has_sessions and not columns_added and not reindex_forced:
                conn.execute("UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1")
                reindex_forced = True

        # v34: sessions_fts gets session_name from _ensure_sessions_fts above

        if current_version < 35:
            logger.info(
                "Migrating → v35: re-index sessions with several models (now ordered by use)"
            )
            has_sessions = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sessions'"
            ).fetchone()
            if has_sessions and not columns_added and not reindex_forced:
                # CASE keeps json_array_length away from values that are not JSON
                conn.execute(
                    "UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1 "
                    "WHERE CASE WHEN json_valid(models_used) "
                    "THEN json_array_length(models_used) > 1 ELSE 0 END"
                )

        if current_version < 36:
            logger.info("Migrating → v36: re-index sessions whose initial prompt is raw <wake> XML")
            has_sessions = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sessions'"
            ).fetchone()
            if has_sessions and not columns_added and not reindex_forced:
                conn.execute(
                    "UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1 "
                    "WHERE initial_prompt LIKE '<wake %'"
                )

    # Record version
    conn.execute(
        "INSERT OR REPLACE INTO schema_version (version) VALUES (?)",
        (SCHEMA_VERSION,),
    )
    conn.commit()

    # Migrations may toggle FK enforcement; after the commit above this takes effect.
    conn.execute("PRAGMA foreign_keys=ON")

    logger.info("Schema version %d applied successfully", SCHEMA_VERSION)


# Sessions columns added after v19; also in SCHEMA_SQL for fresh installs.
_SESSION_COLUMNS = [
    ("subagent_cost", "REAL DEFAULT 0"),
    ("subagent_input_tokens", "INTEGER DEFAULT 0"),
    ("subagent_output_tokens", "INTEGER DEFAULT 0"),
    ("subagent_cache_read_tokens", "INTEGER DEFAULT 0"),
    ("subagent_cache_creation_tokens", "INTEGER DEFAULT 0"),
    ("source_root", "TEXT"),
    ("title_attempted_at", "TEXT"),
    ("ended_by", "TEXT"),
    ("ended_resets_at", "TEXT"),
    ("limit_hit_count", "INTEGER DEFAULT 0"),
    ("session_name", "TEXT"),
]

# subagent_invocations columns added after v27; also in SCHEMA_SQL for fresh installs.
_SUBAGENT_COLUMNS = [
    ("ended_by", "TEXT"),
    ("ended_resets_at", "TEXT"),
    ("limit_hit_count", "INTEGER DEFAULT 0"),
]


def _ensure_subagent_columns(conn: sqlite3.Connection) -> bool:
    """Add missing subagent_invocations columns regardless of schema version; True if any added."""
    existing = {r[1] for r in conn.execute("PRAGMA table_info(subagent_invocations)").fetchall()}
    if not existing:
        return False
    missing = [(n, d) for n, d in _SUBAGENT_COLUMNS if n not in existing]
    for name, ddl in missing:
        conn.execute(f"ALTER TABLE subagent_invocations ADD COLUMN {name} {ddl}")
    if missing:
        conn.commit()
    return bool(missing)

# Columns whose NULL default is already right for existing rows (all local).
_NO_REINDEX_COLUMNS = {"source_root", "title_attempted_at"}


def _ensure_session_columns(conn: sqlite3.Connection) -> bool:
    """Add missing sessions columns regardless of schema version; True if any were added."""
    existing = {r[1] for r in conn.execute("PRAGMA table_info(sessions)").fetchall()}
    if not existing:
        return False
    missing = [(name, ddl) for name, ddl in _SESSION_COLUMNS if name not in existing]
    for name, ddl in missing:
        conn.execute(f"ALTER TABLE sessions ADD COLUMN {name} {ddl}")
    needs_reindex = [n for n, _ in missing if n not in _NO_REINDEX_COLUMNS]
    if needs_reindex:
        logger.info("Added sessions columns %s; forcing a reindex", needs_reindex)
        conn.execute("UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_session_name ON sessions(session_name)")
    conn.commit()
    return bool(needs_reindex)


_SESSIONS_FTS_TRIGGERS = ("sessions_fts_insert", "sessions_fts_delete", "sessions_fts_update")
_SESSIONS_FTS_OBJECTS = {"sessions_fts", *_SESSIONS_FTS_TRIGGERS}


def _ensure_sessions_fts(conn: sqlite3.Connection) -> bool:
    """Recreate missing or outdated sessions_fts objects, rebuild a stale index; True if rebuilt."""
    objects = dict(
        conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE name IN (?, ?, ?, ?, ?)",
            ("sessions", *sorted(_SESSIONS_FTS_OBJECTS)),
        ).fetchall()
    )
    if "sessions" not in objects:
        return False
    # An older Karma can put back triggers without session_name, so each object's SQL is checked.
    stale = sorted(n for n in _SESSIONS_FTS_OBJECTS if "session_name" not in (objects.get(n) or ""))
    if stale:
        logger.warning("Recreating missing or outdated sessions FTS objects %s", stale)
        drops = "".join(f"DROP TRIGGER IF EXISTS {n};\n" for n in _SESSIONS_FTS_TRIGGERS)
        try:
            conn.executescript(
                f"BEGIN IMMEDIATE;\n{drops}DROP TABLE IF EXISTS sessions_fts;\n{_SESSIONS_FTS_SQL}"
                "INSERT INTO sessions_fts(sessions_fts) VALUES('rebuild');\nCOMMIT;"
            )
        except sqlite3.Error:
            conn.rollback()
            raise
        logger.info("Rebuilt the sessions_fts index")
        return True
    try:
        # rank=1 also checks the index against the sessions rows
        conn.execute("INSERT INTO sessions_fts(sessions_fts, rank) VALUES('integrity-check', 1)")
        conn.commit()
        return False
    except sqlite3.DatabaseError:
        conn.rollback()
        logger.warning("sessions_fts is out of sync with sessions")
    conn.execute("INSERT INTO sessions_fts(sessions_fts) VALUES('rebuild')")
    conn.commit()
    logger.info("Rebuilt the sessions_fts index")
    return True


# Child rows whose parent is gone; (table, parent-existence subquery).
_ORPHAN_RULES = [
    (
        "subagent_tools",
        "invocation_id NOT IN (SELECT id FROM subagent_invocations WHERE session_uuid IN (SELECT uuid FROM sessions))",
    ),
    (
        "subagent_skills",
        "invocation_id NOT IN (SELECT id FROM subagent_invocations WHERE session_uuid IN (SELECT uuid FROM sessions))",
    ),
    (
        "subagent_commands",
        "invocation_id NOT IN (SELECT id FROM subagent_invocations WHERE session_uuid IN (SELECT uuid FROM sessions))",
    ),
    ("subagent_invocations", "session_uuid NOT IN (SELECT uuid FROM sessions)"),
    ("session_tools", "session_uuid NOT IN (SELECT uuid FROM sessions)"),
    ("session_skills", "session_uuid NOT IN (SELECT uuid FROM sessions)"),
    ("session_commands", "session_uuid NOT IN (SELECT uuid FROM sessions)"),
    ("message_uuids", "session_uuid NOT IN (SELECT uuid FROM sessions)"),
    ("session_leaf_refs", "session_uuid NOT IN (SELECT uuid FROM sessions)"),
    (
        "shell_polls",
        "shell_row_id NOT IN (SELECT id FROM background_shells WHERE session_uuid IN (SELECT uuid FROM sessions))",
    ),
    ("background_shells", "session_uuid NOT IN (SELECT uuid FROM sessions)"),
    ("cron_jobs", "session_uuid NOT IN (SELECT uuid FROM sessions)"),
    ("cron_state_snapshots", "session_uuid NOT IN (SELECT uuid FROM sessions)"),
]


def _delete_orphan_rows(conn: sqlite3.Connection, tables: tuple = ()) -> int:
    """Delete child rows whose parent no longer exists (only in `tables` if given). Returns rows removed."""
    existing = {
        r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    if "sessions" not in existing:
        return 0
    removed = 0
    for table, predicate in _ORPHAN_RULES:
        if table not in existing or (tables and table not in tables):
            continue
        count = conn.execute(f"DELETE FROM {table} WHERE {predicate}").rowcount
        if count:
            logger.info("Removed %d orphaned rows from %s", count, table)
        removed += count
    return removed


def _restore_background_shells_fk(conn: sqlite3.Connection) -> bool:
    """Rebuild background_shells with its sessions FK, which the v19 rebuild dropped. True if rebuilt."""
    if not conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='background_shells'"
    ).fetchone():
        return False
    fks = conn.execute("PRAGMA foreign_key_list(background_shells)").fetchall()
    if any(fk[2] == "sessions" for fk in fks):
        return False

    # PRAGMA foreign_keys is a no-op inside a transaction, so commit first.
    conn.commit()
    # FK off so the DROP doesn't cascade-delete shell_polls.
    conn.execute("PRAGMA foreign_keys=OFF")
    # Rows the new FK would reject; #107 already treats them as orphans.
    _delete_orphan_rows(conn, ("shell_polls", "background_shells"))
    conn.execute("""
        CREATE TABLE IF NOT EXISTS background_shells_v25 (
            id                       INTEGER PRIMARY KEY AUTOINCREMENT,
            session_uuid             TEXT    NOT NULL,
            tool_use_id              TEXT    NOT NULL,
            shell_id                 TEXT,
            tool_name                TEXT    NOT NULL CHECK (tool_name IN ('Bash','Monitor','Manual')),
            command                  TEXT    NOT NULL,
            command_truncated        INTEGER NOT NULL DEFAULT 0 CHECK (command_truncated IN (0,1)),
            description              TEXT,
            is_persistent            INTEGER NOT NULL DEFAULT 0 CHECK (is_persistent IN (0,1)),
            timeout_ms               INTEGER,
            spawned_at               TEXT    NOT NULL,
            terminated_at            TEXT,
            terminated_by            TEXT    CHECK (terminated_by IN ('kill','natural','timeout','session_end')),
            exit_code                INTEGER,
            poll_count               INTEGER NOT NULL DEFAULT 0,
            total_output_bytes       INTEGER NOT NULL DEFAULT 0,
            last_output_at           TEXT,
            spawn_message_uuid       TEXT,
            output_file_path         TEXT,
            CHECK ((terminated_at IS NULL) = (terminated_by IS NULL)),
            FOREIGN KEY (session_uuid) REFERENCES sessions(uuid) ON DELETE CASCADE,
            UNIQUE(tool_use_id)
        )
    """)
    old_cols = {r[1] for r in conn.execute("PRAGMA table_info(background_shells)").fetchall()}
    cols = ", ".join(
        r[1]
        for r in conn.execute("PRAGMA table_info(background_shells_v25)").fetchall()
        if r[1] in old_cols
    )
    conn.execute(
        f"INSERT OR IGNORE INTO background_shells_v25 ({cols}) SELECT {cols} FROM background_shells"
    )
    conn.execute("DROP TABLE background_shells")
    conn.execute("ALTER TABLE background_shells_v25 RENAME TO background_shells")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_bg_shells_session "
        "ON background_shells(session_uuid, spawned_at DESC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_bg_shells_shell_id "
        "ON background_shells(shell_id) WHERE shell_id IS NOT NULL"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_bg_shells_spawned ON background_shells(spawned_at DESC)"
    )
    conn.commit()
    conn.execute("PRAGMA foreign_keys=ON")
    return True
