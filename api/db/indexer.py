"""
JSONL-to-SQLite indexer.

Walks project directories, detects changed JSONL files via mtime comparison,
and upserts session metadata into SQLite. Reuses Session model's single-pass
_load_metadata() for data extraction.

The indexer is designed to be:
- Incremental: Only re-indexes files whose mtime has changed
- Idempotent: Safe to run multiple times (uses INSERT OR REPLACE)
- Non-blocking: Runs in a background thread on startup
- Resilient: Skips individual session errors without failing the batch
"""

import json
import logging
import sqlite3
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from utils import is_encoded_project_dir

# Ensure api/ is on the import path (needed when called from background thread)
sys.path.insert(0, str(Path(__file__).parent.parent))

logger = logging.getLogger(__name__)

# Sessions whose JSONL was modified within this window are treated as
# potentially still-active, regardless of whether end_time is set.
# (session.end_time is always equal to the last message timestamp — it is
# never None for a session with messages, so it cannot be used to distinguish
# a truly-ended session from an active one.)
_LIVE_FALLBACK_SECS = 30 * 60  # 30 minutes


def _is_session_ended(session_uuid: str, jsonl_mtime: float) -> bool:
    """
    Return True when the session has truly ended.

    Primary: read the live-session state file written by the hooks.
      ENDED   → True   (hooks confirmed shutdown)
      LIVE / WAITING / STALE → False (session still open)
      absent  → fall through to heuristic

    Fallback (no live-session file): assume ended if the JSONL has not been
    touched in the last _LIVE_FALLBACK_SECS seconds.
    """
    state_file = Path.home() / ".claude_karma" / "live-sessions" / f"{session_uuid}.json"
    if state_file.exists():
        try:
            import json as _json

            data = _json.loads(state_file.read_text())
            return data.get("state", "").upper() == "ENDED"
        except Exception:
            pass
    return (time.time() - jsonl_mtime) > _LIVE_FALLBACK_SECS


# Module-level state
_ready = threading.Event()
_indexing_lock = threading.Lock()
_last_health: dict = {}
_last_sync_complete: float = 0.0


def is_db_ready() -> bool:
    """Check if the initial index build has completed."""
    return _ready.is_set()


def wait_for_ready(timeout: float = 30.0) -> bool:
    """Wait for the initial index build to complete."""
    return _ready.wait(timeout=timeout)


def get_last_health() -> dict:
    """Get the most recent DB health metrics."""
    return dict(_last_health)


def get_last_sync_time() -> float:
    """Get the timestamp of the last successful sync completion."""
    return _last_sync_complete


def _reprice_if_pricing_changed(conn: sqlite3.Connection) -> bool:
    """Force a re-parse of every session when model prices differ from those stored costs used."""
    from models.usage import pricing_fingerprint

    current = pricing_fingerprint()
    row = conn.execute("SELECT value FROM index_meta WHERE key = 'pricing_fingerprint'").fetchone()
    if row is not None and row[0] == current:
        return False
    reset = conn.execute("UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1").rowcount
    conn.execute(
        "INSERT OR REPLACE INTO index_meta (key, value) VALUES ('pricing_fingerprint', ?)",
        (current,),
    )
    conn.commit()
    if reset:
        logger.info("Model pricing changed: re-pricing %d sessions", reset)
    return True


def sync_all_projects(conn: sqlite3.Connection) -> dict:
    """
    Sync all project directories into SQLite.

    Walks ~/.claude/projects/, finds all JSONL session files,
    and indexes any that are new or modified since last index.

    Returns:
        Dict with sync statistics: total, indexed, skipped, errors, elapsed
    """
    if not _indexing_lock.acquire(blocking=False):
        logger.info("Indexing already in progress, skipping")
        return {"status": "already_running"}

    try:
        from config import settings

        start = time.time()
        projects_dir = settings.projects_dir

        if not projects_dir.exists():
            logger.warning("Projects directory does not exist: %s", projects_dir)
            _ready.set()
            return {"status": "no_projects_dir"}

        stats = {"total": 0, "indexed": 0, "skipped": 0, "errors": 0}
        _reprice_if_pricing_changed(conn)

        from services.desktop_sessions import (
            get_real_project_encoded_name,
            is_worktree_project,
        )
        from services.session_copies import superseded_copies

        # Two-pass indexing: normal projects first, then worktrees
        project_dirs = [
            d for d in projects_dir.iterdir() if d.is_dir() and is_encoded_project_dir(d.name)
        ]
        worktree_dirs = [d for d in project_dirs if is_worktree_project(d.name)]
        real_project_paths = {}
        # A session copied into a worktree dir: index only its most complete copy
        superseded = superseded_copies(
            [d for d in project_dirs if d not in worktree_dirs] + worktree_dirs
        )

        # First pass: normal projects
        for encoded_dir in project_dirs:
            if encoded_dir in worktree_dirs:
                continue

            try:
                project_stats = sync_project(
                    conn, encoded_dir, skip_uuids=superseded.get(encoded_dir)
                )
                stats["total"] += project_stats["total"]
                stats["indexed"] += project_stats["indexed"]
                stats["skipped"] += project_stats["skipped"]
                stats["errors"] += project_stats["errors"]
            except Exception as e:
                logger.warning("Error syncing project %s: %s", encoded_dir.name, e)
                stats["errors"] += 1

            # Collect project_path for worktree remapping
            paths = _session_project_paths(conn, encoded_dir.name)
            if paths:
                real_project_paths[encoded_dir.name] = _resolve_project_path(encoded_dir.name, paths)

        # Second pass: worktree dirs -> resolve -> index under real project
        for wt_dir in worktree_dirs:
            try:
                session_uuids = [
                    f.stem for f in wt_dir.glob("*.jsonl") if not f.name.startswith("agent-")
                ]
                real_encoded = get_real_project_encoded_name(wt_dir.name, session_uuids)
                if real_encoded:
                    real_path = real_project_paths.get(real_encoded)
                    # Determine session source: CLI worktrees (per-repo .claude/worktrees/
                    # or .worktrees/) don't come from Desktop — let auto-detect handle it
                    from services.desktop_sessions import (
                        _extract_project_prefix_from_worktree,
                    )

                    wt_source = (
                        None  # auto-detect per session
                        if _extract_project_prefix_from_worktree(wt_dir.name)
                        else "desktop"
                    )
                    project_stats = sync_project(
                        conn,
                        wt_dir,
                        encoded_name_override=real_encoded,
                        project_path_override=real_path,
                        session_source=wt_source,
                        skip_uuids=superseded.get(wt_dir),
                    )
                else:
                    # Can't resolve — index as standalone (graceful degradation)
                    logger.warning(
                        "Cannot resolve worktree %s to real project, indexing standalone",
                        wt_dir.name,
                    )
                    project_stats = sync_project(conn, wt_dir, skip_uuids=superseded.get(wt_dir))
                stats["total"] += project_stats["total"]
                stats["indexed"] += project_stats["indexed"]
                stats["skipped"] += project_stats["skipped"]
                stats["errors"] += project_stats["errors"]
            except Exception as e:
                logger.warning("Error syncing worktree %s: %s", wt_dir.name, e)
                stats["errors"] += 1

        # Third pass: sessions synced from other machines (extra session roots)
        _sync_extra_roots(conn, stats, real_project_paths)

        # Clean up stale sessions (files deleted from disk)
        _cleanup_stale_sessions(conn, projects_dir)

        # Ingest optional cron live-state hook output. Idempotent via
        # UNIQUE(session_uuid, trigger_event, captured_at).
        try:
            from db.indexer_shells_cron import sync_cron_state_snapshots

            inserted = sync_cron_state_snapshots(conn, settings.karma_base)
            if inserted:
                logger.info("Ingested %d new cron-state snapshots", inserted)
        except Exception as e:
            logger.warning("cron-state snapshot ingestion failed: %s", e)

        # Update project summary table
        _update_project_summaries(conn)

        elapsed = time.time() - start
        stats["elapsed"] = round(elapsed, 2)

        logger.info(
            "Index sync complete: %d total, %d indexed, %d skipped, %d errors in %.2fs",
            stats["total"],
            stats["indexed"],
            stats["skipped"],
            stats["errors"],
            elapsed,
        )

        # Log DB health metrics
        try:
            health = _log_db_health(conn)
            stats["health"] = health
        except Exception as e:
            logger.warning("Health check failed: %s", e)

        # Update last sync timestamp
        global _last_sync_complete
        _last_sync_complete = time.time()

        _ready.set()
        return stats

    finally:
        _indexing_lock.release()


def sync_project(
    conn: sqlite3.Connection,
    project_dir: Path,
    encoded_name_override: Optional[str] = None,
    project_path_override: Optional[str] = None,
    session_source: Optional[str] = None,
    source_root: Optional[str] = None,
    skip_uuids: Optional[set[str]] = None,
) -> dict:
    """
    Sync a single project directory into SQLite.

    Compares JSONL file mtimes against stored values and only re-indexes
    files that have changed.

    Args:
        conn: SQLite connection
        project_dir: Path to project directory (e.g., ~/.claude/projects/-Users-me-repo)
        encoded_name_override: Store sessions under this project name instead of dir name
                              (used for worktree -> real project remapping)
        project_path_override: Use this project path instead of detecting from session data
        session_source: Tag sessions with this source (e.g., "desktop")
        source_root: Extra session root name for synced dirs (None = local)
        skip_uuids: Session UUIDs to leave alone (already indexed from this machine)

    Returns:
        Dict with per-project sync statistics
    """
    encoded_name = encoded_name_override or project_dir.name
    # Track the actual directory for stale session cleanup
    source_encoded_name = project_dir.name if encoded_name_override else None
    stats = {"total": 0, "indexed": 0, "skipped": 0, "errors": 0}

    # Load current mtimes + v13 reindex flag from DB for this project.
    # The flag column may not yet exist on older schemas — fall back to {}.
    try:
        rows = conn.execute(
            "SELECT uuid, jsonl_mtime, jsonl_size, needs_shell_cron_reindex, source_root "
            "FROM sessions WHERE project_encoded_name = ?",
            (encoded_name,),
        ).fetchall()
        # A row indexed from another root must be re-indexed from this one
        db_mtimes = {
            row["uuid"]: row["jsonl_mtime"] for row in rows if row["source_root"] == source_root
        }
        db_sizes = {row["uuid"]: row["jsonl_size"] for row in rows}
        needs_backfill = {row["uuid"]: bool(row["needs_shell_cron_reindex"]) for row in rows}
    except sqlite3.OperationalError:
        rows = conn.execute(
            "SELECT uuid, jsonl_mtime FROM sessions WHERE project_encoded_name = ?",
            (encoded_name,),
        ).fetchall()
        db_mtimes = {row["uuid"]: row["jsonl_mtime"] for row in rows}
        db_sizes = {}
        needs_backfill = {}

    for jsonl_path in project_dir.glob("*.jsonl"):
        # Skip agent files and non-session files
        if jsonl_path.name.startswith("agent-"):
            continue

        uuid = jsonl_path.stem
        if skip_uuids and uuid in skip_uuids:
            continue
        stats["total"] += 1

        try:
            file_stat = jsonl_path.stat()
            current_mtime = file_stat.st_mtime
            current_size = file_stat.st_size

            # mtime unchanged: skip the full re-index. But if the v13
            # bg-shells/cron backfill is still pending for this row, run
            # the lightweight extraction-only pass.
            unchanged = uuid in db_mtimes and abs(db_mtimes[uuid] - current_mtime) < 0.001
            # A synced copy can carry its final mtime before the data lands (cp -p, SMB)
            if unchanged and source_root is not None and db_sizes.get(uuid) != current_size:
                unchanged = False
            if unchanged:
                if needs_backfill.get(uuid):
                    try:
                        _backfill_shells_cron(conn, jsonl_path, uuid)
                        stats["indexed"] += 1
                    except Exception as e:
                        logger.debug("backfill shells/cron error for %s: %s", uuid, e)
                        stats["errors"] += 1
                else:
                    stats["skipped"] += 1
                continue

            # Index this session
            _index_session(
                conn,
                jsonl_path,
                encoded_name,
                current_mtime,
                current_size,
                project_path_override=project_path_override,
                session_source=session_source,
                source_encoded_name=source_encoded_name,
                source_root=source_root,
            )
            stats["indexed"] += 1

        except Exception as e:
            logger.debug("Error indexing %s/%s: %s", encoded_name, uuid, e)
            stats["errors"] += 1

    # Commit after each project
    conn.commit()
    return stats


def _index_session(
    conn: sqlite3.Connection,
    jsonl_path: Path,
    encoded_name: str,
    mtime: float,
    size: int,
    project_path_override: Optional[str] = None,
    session_source: Optional[str] = None,
    source_encoded_name: Optional[str] = None,
    source_root: Optional[str] = None,
) -> None:
    """
    Extract metadata from a session JSONL and upsert into SQLite.

    Uses the Session model's _load_metadata() for single-pass extraction,
    then writes the computed values to the sessions table.

    Args:
        project_path_override: Use this path instead of detecting from session data
        session_source: Tag session with this source (e.g., "desktop")
        source_encoded_name: The actual directory name where the JSONL lives
                            (differs from encoded_name for remapped worktree sessions)
        source_root: Extra session root name the JSONL was synced from (None = local)
    """
    from models import Session
    from models.side_entries import read_session_name
    from models.usage import TokenUsage
    from utils import get_initial_prompt

    uuid = jsonl_path.stem

    # Parse session (triggers _load_metadata via property access)
    session = Session.from_path(jsonl_path)

    # Skip empty sessions
    if session.message_count == 0:
        # Remove from DB if it was previously indexed
        _delete_session_rows(conn, [uuid])
        return

    # Extract all metadata
    usage = session.get_usage_summary()
    tools_used = session.get_tools_used()
    skills_used = session.get_skills_used()
    skills_mentioned = session.get_skills_mentioned()
    commands_used = session.get_commands_used()
    models_used = session.get_models_used()
    git_branches = list(session.get_git_branches())
    session_titles = session.session_titles or []
    initial_prompt = get_initial_prompt(session, max_length=500)

    # Count subagents via filesystem (fast, no JSONL parse)
    subagent_paths = session.list_subagent_paths()
    # Files, not agents: an agent split over two files counts once
    subagent_count = len({p.name for p in subagent_paths})
    subagents = session.list_subagents() if subagent_count else []
    subagent_cost = sum(agent.get_total_cost() for agent in subagents)
    subagent_usage = sum((agent.get_usage_summary() for agent in subagents), TokenUsage.zero())

    # Detect project_path from session data (or use override for worktrees)
    project_path = project_path_override or _detect_project_path(session, encoded_name)

    # Auto-detect session source from Desktop metadata if not provided
    if session_source is None:
        from services.desktop_sessions import get_session_source

        session_source = get_session_source(uuid)

    err = session.api_error_summary

    # Upsert session. ON CONFLICT instead of INSERT OR REPLACE: REPLACE deletes the
    # row and cascades to every child table, churning shell/cron ids on each re-index.
    conn.execute(
        f"""
        INSERT INTO sessions (
            uuid, slug, project_encoded_name, project_path,
            start_time, end_time, message_count, duration_seconds,
            input_tokens, output_tokens, cache_creation_tokens, cache_read_tokens,
            total_cost, subagent_cost, subagent_input_tokens, subagent_output_tokens,
            subagent_cache_read_tokens, subagent_cache_creation_tokens,
            initial_prompt, git_branch, models_used,
            session_titles, is_continuation_marker, was_compacted,
            compaction_count, file_snapshot_count, subagent_count,
            jsonl_mtime, jsonl_size, session_source, source_encoded_name,
            source_root, ended_by, ended_resets_at, limit_hit_count, session_name, indexed_at
        ) VALUES (
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?,
            ?, ?, ?,
            ?, ?, ?,
            ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?, ?, datetime('now')
        )
        ON CONFLICT(uuid) DO UPDATE SET {_SESSION_UPSERT_SET}
        """,
        (
            uuid,
            session.slug,
            encoded_name,
            project_path,
            session.start_time.isoformat() if session.start_time else None,
            session.end_time.isoformat() if session.end_time else None,
            session.message_count,
            session.duration_seconds,
            usage.total_input,
            usage.output_tokens,
            usage.cache_creation_input_tokens,
            usage.cache_read_input_tokens,
            session.get_total_cost(),
            subagent_cost,
            subagent_usage.total_input,
            subagent_usage.output_tokens,
            subagent_usage.cache_read_input_tokens,
            subagent_usage.cache_creation_input_tokens,
            initial_prompt,
            git_branches[0] if git_branches else None,
            json.dumps(models_used) if models_used else None,
            json.dumps(session_titles) if session_titles else None,
            1 if session.is_continuation_marker else 0,
            1 if session.was_compacted else 0,
            session.compaction_summary_count,
            session.file_snapshot_count,
            subagent_count,
            mtime,
            size,
            session_source,
            source_encoded_name,
            source_root,
            err.ended_by,
            err.ended_resets_at.isoformat() if err.ended_resets_at else None,
            err.limit_hit_count,
            read_session_name(jsonl_path),
        ),
    )

    # Replace usage buckets for the session plus all its subagents
    from models.usage import merge_usage_buckets

    buckets = merge_usage_buckets(
        session.get_usage_buckets(), *(agent.get_usage_buckets() for agent in subagents)
    )
    conn.execute("DELETE FROM session_usage_buckets WHERE session_uuid = ?", (uuid,))
    if buckets:
        conn.executemany(
            """INSERT INTO session_usage_buckets
               (session_uuid, bucket_start, model, input_tokens, output_tokens,
                cache_creation_tokens, cache_read_tokens, cost_usd)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    uuid,
                    start,
                    model,
                    b.usage.input_tokens,
                    b.usage.output_tokens,
                    b.usage.cache_creation_input_tokens,
                    b.usage.cache_read_input_tokens,
                    b.cost,
                )
                for (start, model), b in buckets.items()
            ],
        )

    # Upsert tool usage (INSERT OR REPLACE + cleanup to avoid DELETE gap)
    if tools_used:
        for tool_name, count in tools_used.items():
            conn.execute(
                "INSERT OR REPLACE INTO session_tools VALUES (?, ?, ?)", (uuid, tool_name, count)
            )
        # Remove tools no longer present
        placeholders = ",".join("?" * len(tools_used))
        conn.execute(
            f"DELETE FROM session_tools WHERE session_uuid = ? AND tool_name NOT IN ({placeholders})",
            (uuid, *tools_used.keys()),
        )
    else:
        conn.execute("DELETE FROM session_tools WHERE session_uuid = ?", (uuid,))

    # Upsert skill usage with invocation_source
    # Keys are (skill_name, invocation_source) tuples
    # skills_used = actual invocations (slash_command, skill_tool)
    # skills_mentioned = text_detection only (user referenced but didn't invoke)
    conn.execute("DELETE FROM session_skills WHERE session_uuid = ?", (uuid,))
    all_skills = {**skills_used, **skills_mentioned}
    if all_skills:
        for (skill_name, source), count in all_skills.items():
            conn.execute(
                "INSERT OR REPLACE INTO session_skills (session_uuid, skill_name, invocation_source, count) VALUES (?, ?, ?, ?)",
                (uuid, skill_name, source, count),
            )

    # Upsert command usage with invocation_source
    # Keys are (command_name, invocation_source) tuples
    conn.execute("DELETE FROM session_commands WHERE session_uuid = ?", (uuid,))
    if commands_used:
        for (cmd_name, source), count in commands_used.items():
            conn.execute(
                "INSERT OR REPLACE INTO session_commands (session_uuid, command_name, invocation_source, count) VALUES (?, ?, ?, ?)",
                (uuid, cmd_name, source, count),
            )

    # Upsert message UUIDs (for continuation lookup)
    conn.execute("DELETE FROM message_uuids WHERE session_uuid = ?", (uuid,))
    msg_uuids = []
    for msg in session.iter_messages():
        if hasattr(msg, "uuid") and msg.uuid:
            msg_uuids.append((msg.uuid, uuid))
    if msg_uuids:
        conn.executemany(
            "INSERT OR IGNORE INTO message_uuids (message_uuid, session_uuid) VALUES (?, ?)",
            msg_uuids,
        )

    # Upsert session leaf_uuid references (for chain detection)
    conn.execute("DELETE FROM session_leaf_refs WHERE session_uuid = ?", (uuid,))
    leaf_uuids = session.project_context_leaf_uuids
    if leaf_uuids:
        conn.executemany(
            "INSERT OR IGNORE INTO session_leaf_refs (session_uuid, leaf_uuid) VALUES (?, ?)",
            [(uuid, lu) for lu in leaf_uuids],
        )

    # Upsert subagent invocations
    _delete_subagent_rows(conn, [uuid])
    if subagent_count > 0:
        try:
            from services.subagent_types import get_all_subagent_types

            subagent_types = get_all_subagent_types(jsonl_path, subagent_paths)
            for subagent in subagents:
                subagent_type = subagent_types.get(subagent.agent_id, "_unknown")
                if subagent_type == "_unknown":
                    logger.debug(
                        "Skipping unclassified subagent %s in session %s", subagent.agent_id, uuid
                    )
                    continue
                usage = subagent.get_usage_summary()
                duration = subagent.duration_seconds or 0.0
                sub_err = subagent.api_error_summary
                conn.execute(
                    """INSERT INTO subagent_invocations
                       (session_uuid, agent_id, subagent_type, input_tokens,
                        output_tokens, cost_usd, duration_seconds, started_at,
                        ended_by, ended_resets_at, limit_hit_count)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        uuid,
                        subagent.agent_id,
                        subagent_type,
                        usage.total_input,
                        usage.output_tokens,
                        subagent.get_total_cost(),
                        duration,
                        subagent.start_time.isoformat() if subagent.start_time else None,
                        sub_err.ended_by,
                        sub_err.ended_resets_at.isoformat() if sub_err.ended_resets_at else None,
                        sub_err.limit_hit_count,
                    ),
                )

                invocation_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

                # Count tool/skill/command usage from subagent messages
                # skill_counts/command_counts use (name, source) tuple keys
                tool_counts = {}
                skill_counts = {}
                command_counts = {}
                for msg in subagent.iter_messages():
                    # Check if this is an AssistantMessage with tool_names property
                    if hasattr(msg, "tool_names"):
                        for tool_name in msg.tool_names:
                            tool_counts[tool_name] = tool_counts.get(tool_name, 0) + 1
                    # Extract skill/command from Skill tool inputs
                    if hasattr(msg, "content_blocks"):
                        for block in msg.content_blocks:
                            if (
                                hasattr(block, "name")
                                and block.name == "Skill"
                                and hasattr(block, "input")
                                and block.input
                            ):
                                skill_name = block.input.get("skill")
                                if skill_name:
                                    from command_helpers import (
                                        classify_invocation,
                                        expand_plugin_short_name,
                                        is_command_category,
                                        is_skill_category,
                                    )

                                    # Normalize short-form plugin names
                                    skill_name = expand_plugin_short_name(skill_name)
                                    kind = classify_invocation(skill_name, source="skill_tool")
                                    source = "skill_tool"
                                    if is_skill_category(kind):
                                        key = (skill_name, source)
                                        skill_counts[key] = skill_counts.get(key, 0) + 1
                                    elif is_command_category(kind):
                                        key = (skill_name, source)
                                        command_counts[key] = command_counts.get(key, 0) + 1

                if tool_counts:
                    conn.executemany(
                        "INSERT INTO subagent_tools (invocation_id, tool_name, count) VALUES (?, ?, ?)",
                        [(invocation_id, name, count) for name, count in tool_counts.items()],
                    )
                if skill_counts:
                    conn.executemany(
                        "INSERT INTO subagent_skills (invocation_id, skill_name, invocation_source, count) VALUES (?, ?, ?, ?)",
                        [
                            (invocation_id, name, source, count)
                            for (name, source), count in skill_counts.items()
                        ],
                    )
                if command_counts:
                    conn.executemany(
                        "INSERT INTO subagent_commands (invocation_id, command_name, invocation_source, count) VALUES (?, ?, ?, ?)",
                        [
                            (invocation_id, name, source, count)
                            for (name, source), count in command_counts.items()
                        ],
                    )
        except Exception as e:
            logger.warning("Error indexing subagent invocations for %s: %s", uuid, e)

    # v13: bg-shells/cron extraction pass. Runs whenever mtime changed
    # (i.e. whenever _index_session is called) and on backfill via
    # _backfill_shells_cron(). Wrapped in try/except so a parser bug
    # cannot break the main indexer.
    try:
        from db.indexer_shells_cron import (
            extract_shells_and_cron,
            persist_shells_and_cron,
        )

        shells, polls, crons = extract_shells_and_cron(
            jsonl_path,
            uuid,
            session_ended=_is_session_ended(uuid, mtime),
        )
        persist_shells_and_cron(conn, uuid, shells, polls, crons)
    except Exception as e:
        logger.warning("Error indexing bg-shells/cron for %s: %s", uuid, e)


def _backfill_shells_cron(
    conn: sqlite3.Connection,
    jsonl_path: Path,
    session_uuid: str,
) -> None:
    """
    Lightweight pass: extract + persist only bg-shells/cron for an existing
    session whose mtime hasn't changed but whose needs_shell_cron_reindex
    flag is set (e.g. post-v13 migration).

    Skips all the heavy Session model parsing in _index_session().
    """
    from db.indexer_shells_cron import (
        extract_shells_and_cron,
        persist_shells_and_cron,
    )

    shells, polls, crons = extract_shells_and_cron(
        jsonl_path,
        session_uuid,
        session_ended=_is_session_ended(session_uuid, jsonl_path.stat().st_mtime),
    )
    persist_shells_and_cron(conn, session_uuid, shells, polls, crons)


def _detect_project_path(session, encoded_name: str) -> Optional[str]:
    """
    Detect the real project path from session data or encoded name.

    Tries working directories first, then decodes the encoded name.
    """
    from models.project import Project

    # The cwd Claude Code named the dir after, else the one the session started in
    working_dirs = session.get_working_directories()
    if working_dirs:
        return next(
            (d for d in working_dirs if Project.encodes_to(d, encoded_name)), working_dirs[0]
        )

    # Fallback: Decode from encoded name (lossy for paths with hyphens).
    # Only use the decoded path if it actually exists on disk, to avoid
    # storing wrong paths (e.g. "claude-karma" → "claude/karma").
    decoded = Project.decode_path(encoded_name)
    if Path(decoded).is_dir():
        return decoded

    # Don't store a bad path — let _update_project_summaries resolve it
    # from sibling sessions that have working directory data.
    return None


def _sync_extra_roots(
    conn: sqlite3.Connection, stats: dict, real_project_paths: dict[str, str]
) -> None:
    """Index project dirs from extra session roots under their canonical project."""
    from services.session_copies import superseded_copies
    from services.session_roots import get_remote_dirs, invalidate

    # Pick up roots-config edits and new remote dirs on every full index pass
    invalidate()
    remote_dirs = get_remote_dirs()
    if not remote_dirs:
        return

    # A session indexed from this machine wins over a synced copy of it
    local_uuids = {
        row[0] for row in conn.execute("SELECT uuid FROM sessions WHERE source_root IS NULL")
    }
    # One session in several synced dirs (worktree copy, two roots): index its most complete copy
    superseded = superseded_copies(rd.path for rd in remote_dirs)
    for rd in remote_dirs:
        try:
            project_stats = sync_project(
                conn,
                rd.path,
                encoded_name_override=rd.canonical,
                project_path_override=real_project_paths.get(rd.canonical) if rd.merged else None,
                session_source=None,
                source_root=rd.root.name,
                skip_uuids=local_uuids | superseded.get(rd.path, set()),
            )
            for key in ("total", "indexed", "skipped", "errors"):
                stats[key] += project_stats[key]
        except Exception as e:
            logger.warning("Error syncing %s from root %s: %s", rd.path.name, rd.root.name, e)
            stats["errors"] += 1


def _cleanup_stale_sessions(conn: sqlite3.Connection, projects_dir: Path) -> None:
    """
    Remove sessions from DB whose JSONL files no longer exist on disk.

    This handles deleted sessions and renamed/moved project directories.
    Uses source_encoded_name (the actual directory) for worktree-remapped sessions,
    falling back to project_encoded_name for normal sessions.
    """
    import os

    # Get all sessions grouped by their actual source directory
    # source_encoded_name is set for worktree-remapped sessions;
    # for normal sessions it's NULL and we use project_encoded_name
    from services.session_roots import projects_dir_for_root, roots_config_ok

    # A root missing from a config that failed to load is not a removed root
    roots_known = roots_config_ok()
    session_rows = conn.execute(
        "SELECT uuid, COALESCE(source_encoded_name, project_encoded_name) as source_dir, "
        "source_root FROM sessions"
    ).fetchall()

    # Group by (extra root, source directory)
    by_dir: dict[tuple[Optional[str], str], list[str]] = {}
    for row in session_rows:
        by_dir.setdefault((row["source_root"], row["source_dir"]), []).append(row["uuid"])

    stale_uuids = []

    for (source_root, source_dir), uuids in by_dir.items():
        root_projects_dir = (
            projects_dir if source_root is None else projects_dir_for_root(source_root)
        )
        if root_projects_dir is None:
            # Root removed from the config: drop its sessions
            if roots_known:
                stale_uuids.extend(uuids)
            continue
        if source_root is not None and not root_projects_dir.is_dir():
            # Root offline (drive unmounted, sync paused): keep its sessions
            continue
        project_dir = root_projects_dir / source_dir

        # Build set of existing UUIDs on disk using scandir (single traversal)
        existing_uuids = set()
        if project_dir.exists():
            try:
                for entry in os.scandir(project_dir):
                    if (
                        entry.is_file()
                        and entry.name.endswith(".jsonl")
                        and not entry.name.startswith("agent-")
                    ):
                        existing_uuids.add(entry.name[:-6])  # Remove .jsonl extension
            except OSError as e:
                logger.warning("Error scanning project directory %s: %s", source_dir, e)
                if source_root is not None:
                    continue

        for uuid in uuids:
            if uuid not in existing_uuids:
                stale_uuids.append(uuid)

    if stale_uuids:
        _delete_session_rows(conn, stale_uuids)
        conn.commit()
        logger.info("Removed %d stale sessions from index", len(stale_uuids))


# Every indexed sessions column except uuid; needs_shell_cron_reindex is left untouched.
_SESSION_UPSERT_SET = ", ".join(
    f"{col} = excluded.{col}"
    for col in (
        "slug project_encoded_name project_path start_time end_time message_count "
        "duration_seconds input_tokens output_tokens cache_creation_tokens cache_read_tokens "
        "total_cost subagent_cost subagent_input_tokens subagent_output_tokens "
        "subagent_cache_read_tokens subagent_cache_creation_tokens "
        "initial_prompt git_branch models_used is_continuation_marker "
        "was_compacted compaction_count file_snapshot_count subagent_count jsonl_mtime jsonl_size "
        "session_source source_encoded_name source_root ended_by ended_resets_at "
        "limit_hit_count session_name indexed_at"
    ).split()
)
# A title written by the SessionEnd hook is not in the transcript: a re-index must not clear it
_SESSION_UPSERT_SET += (
    ", session_titles = COALESCE(excluded.session_titles, sessions.session_titles)"
)

# Session-scoped tables deleted when a session leaves the index (children before parents).
_SUBAGENT_CHILD_TABLES = ("subagent_tools", "subagent_skills", "subagent_commands")
_SESSION_CHILD_TABLES = (
    "session_tools",
    "session_skills",
    "session_commands",
    "message_uuids",
    "session_leaf_refs",
    "background_shells",
    "cron_jobs",
    "cron_state_snapshots",
    "session_usage_buckets",
)
_DELETE_CHUNK = 500


def _chunks(items: list, size: int = _DELETE_CHUNK):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def _delete_subagent_rows(conn: sqlite3.Connection, uuids: list) -> None:
    """Delete subagent invocations for these sessions, children first (no cascade reliance)."""
    for chunk in _chunks(list(uuids)):
        ph = ",".join("?" * len(chunk))
        parent = f"SELECT id FROM subagent_invocations WHERE session_uuid IN ({ph})"
        for table in _SUBAGENT_CHILD_TABLES:
            conn.execute(f"DELETE FROM {table} WHERE invocation_id IN ({parent})", chunk)
        conn.execute(f"DELETE FROM subagent_invocations WHERE session_uuid IN ({ph})", chunk)


def _count_orphan_rows(conn: sqlite3.Connection) -> int:
    """FK violations, plus orphaned shells on DBs where the v19 rebuild dropped that FK."""
    count = conn.execute("SELECT COUNT(*) FROM pragma_foreign_key_check").fetchone()[0]
    if not conn.execute("PRAGMA foreign_key_list(background_shells)").fetchall():
        count += conn.execute(
            "SELECT COUNT(*) FROM background_shells WHERE session_uuid NOT IN (SELECT uuid FROM sessions)"
        ).fetchone()[0]
    return count


def _delete_session_rows(conn: sqlite3.Connection, uuids: list) -> None:
    """Remove sessions and every row that hangs off them, without relying on FK cascade."""
    uuids = list(uuids)
    _delete_subagent_rows(conn, uuids)
    for chunk in _chunks(uuids):
        ph = ",".join("?" * len(chunk))
        conn.execute(
            f"DELETE FROM shell_polls WHERE shell_row_id IN "
            f"(SELECT id FROM background_shells WHERE session_uuid IN ({ph}))",
            chunk,
        )
        for table in _SESSION_CHILD_TABLES:
            conn.execute(f"DELETE FROM {table} WHERE session_uuid IN ({ph})", chunk)
        conn.execute(f"DELETE FROM sessions WHERE uuid IN ({ph})", chunk)


def _session_project_paths(conn: sqlite3.Connection, encoded_name: str) -> list[str]:
    """Distinct non-null project_path values of a project's sessions."""
    rows = conn.execute(
        "SELECT DISTINCT project_path FROM sessions WHERE project_encoded_name = ? AND project_path IS NOT NULL",
        (encoded_name,),
    ).fetchall()
    return [r[0] for r in rows]


def _resolve_project_path(encoded_name: str, candidate_paths: list) -> str:
    """Pick the project_path whose encoding matches the encoded_name.

    When multiple paths encode to the same string (lossy encoding — hyphens
    and slashes both become '-'), prefers the path that exists on disk.
    Falls back to shortest path if no encoding match is found.
    """
    from pathlib import Path

    from models.project import Project

    if not candidate_paths:
        # Last resort: decode from encoded name (lossy for hyphenated paths)
        return Project.decode_path(encoded_name)

    # Find all paths whose encoding matches the encoded_name
    # (multiple paths can match due to lossy encoding: / and - both become -)
    matches = [p for p in candidate_paths if p and Project.encodes_to(p, encoded_name)]

    if matches:
        matches.sort(key=lambda p: Project.encode_path(p) != encoded_name)  # exact case first
        # Prefer the match that exists on disk
        for path in matches:
            if Path(path).is_dir():
                return path
        return matches[0]

    # Fallback: shortest path (closest to project root)
    return min((p for p in candidate_paths if p), key=len, default=candidate_paths[0] or "")


def _update_project_summaries(conn: sqlite3.Connection) -> None:
    """
    Update the projects summary table from aggregated session data.
    Uses INSERT OR REPLACE to avoid race condition between DELETE and INSERT.
    Computes slug and display_name for URL beautification, and reads
    `git_identity` (canonical owner/repo) from each project_path so that
    cross-cutting views can aggregate worktrees, subdir checkouts, and
    other encoded_name variants that represent the same logical repo.
    """
    from pathlib import Path

    from config import settings
    from services.desktop_sessions import is_worktree_project
    from services.git_identity import read_git_identity
    from services.session_roots import (
        get_extra_roots,
        primary_dir_for,
        read_sidecar,
        write_sidecar,
    )
    from utils import compute_project_slug, path_basename, resolve_git_root

    # Never write into ~/.claude/projects unless the user opted into extra roots
    publish_sidecars = bool(get_extra_roots())
    rows = conn.execute(
        """
        SELECT
            project_encoded_name,
            COUNT(*) as session_count,
            MAX(start_time) as last_activity
        FROM sessions
        GROUP BY project_encoded_name
        """
    ).fetchall()

    for row in rows:
        encoded_name = row[0]
        session_count = row[1]
        last_activity = row[2]

        # Find the correct project_path by encoding-match (not arbitrary GROUP BY)
        project_path = _resolve_project_path(encoded_name, _session_project_paths(conn, encoded_name))

        slug = compute_project_slug(encoded_name, project_path)
        display_name = path_basename(project_path) if project_path else encoded_name
        git_identity = read_git_identity(project_path)
        # Warm the cache /projects reads, so the page never waits on git
        if project_path and Path(project_path).is_dir():
            git_root = resolve_git_root(project_path.replace("\\", "/"))
            # Sidecar lets other machines' Karma match this project by git identity
            if publish_sidecars:
                write_sidecar(
                    settings.projects_dir / encoded_name, git_identity, project_path, git_root
                )
        if not git_identity:
            # Remote-only project: its path doesn't exist here, the sidecar knows
            remote = primary_dir_for(encoded_name)
            sidecar = read_sidecar(remote.path) if remote else None
            git_identity = (sidecar or {}).get("git_identity")

        conn.execute(
            """
            INSERT OR REPLACE INTO projects
                (encoded_name, project_path, slug, display_name,
                 session_count, last_activity, git_identity)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                encoded_name,
                project_path,
                slug,
                display_name,
                session_count,
                last_activity,
                git_identity,
            ),
        )

    # Session-less rows: drop worktree or dir-less ones, keep the rest with a zero count
    empty = [
        r[0]
        for r in conn.execute(
            "SELECT encoded_name FROM projects WHERE encoded_name NOT IN "
            "(SELECT project_encoded_name FROM sessions WHERE project_encoded_name IS NOT NULL)"
        )
    ]
    if empty:
        gone = [
            n for n in empty if is_worktree_project(n) or not (settings.projects_dir / n).is_dir()
        ]
        kept = set(empty) - set(gone)
        conn.executemany("DELETE FROM projects WHERE encoded_name = ?", [(n,) for n in gone])
        conn.executemany(
            "UPDATE projects SET session_count = 0 WHERE encoded_name = ?", [(n,) for n in kept]
        )
    conn.commit()


def _log_db_health(conn: sqlite3.Connection) -> dict:
    """
    Log database health metrics and auto-vacuum if needed.

    Returns dict with health metrics for use by /health endpoint.
    """
    from db.connection import get_db_path

    metrics = {}

    try:
        db_path = get_db_path()

        # DB file size
        if db_path.exists():
            metrics["db_size_bytes"] = db_path.stat().st_size
            metrics["db_size_kb"] = round(db_path.stat().st_size / 1024, 1)

        # WAL file size
        wal_path = db_path.parent / (db_path.name + "-wal")
        if wal_path.exists():
            metrics["wal_size_bytes"] = wal_path.stat().st_size
            metrics["wal_size_kb"] = round(wal_path.stat().st_size / 1024, 1)

        # Row counts
        metrics["session_count"] = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        metrics["invocation_count"] = conn.execute(
            "SELECT COUNT(*) FROM subagent_invocations"
        ).fetchone()[0]
        metrics["subagent_skills_count"] = conn.execute(
            "SELECT COUNT(*) FROM subagent_skills"
        ).fetchone()[0]
        metrics["subagent_commands_count"] = conn.execute(
            "SELECT COUNT(*) FROM subagent_commands"
        ).fetchone()[0]

        # Orphaned child rows (issue #107); should always be 0
        try:
            metrics["fk_violations"] = _count_orphan_rows(conn)
            if metrics["fk_violations"]:
                logger.warning("DB has %d orphaned child rows", metrics["fk_violations"])
        except sqlite3.Error as e:
            logger.warning("Orphan check failed: %s", e)

        # Fragmentation check
        page_count = conn.execute("PRAGMA page_count").fetchone()[0]
        freelist_count = conn.execute("PRAGMA freelist_count").fetchone()[0]

        if page_count > 0:
            fragmentation = freelist_count / page_count
            metrics["fragmentation_pct"] = round(fragmentation * 100, 1)

            # Auto-vacuum if fragmentation > 10%
            if fragmentation > 0.10:
                logger.info(
                    "DB fragmentation at %.1f%%, running VACUUM",
                    fragmentation * 100,
                )
                conn.execute("VACUUM")
                metrics["vacuumed"] = True

        logger.info(
            "DB health: size=%sKB, sessions=%d, invocations=%d, fragmentation=%.1f%%",
            metrics.get("db_size_kb", "?"),
            metrics.get("session_count", 0),
            metrics.get("invocation_count", 0),
            metrics.get("fragmentation_pct", 0),
        )

    except Exception as e:
        logger.warning("DB health check failed: %s", e)
        metrics["error"] = str(e)

    global _last_health
    _last_health = metrics

    return metrics


async def run_periodic_sync(interval_seconds: int = 300) -> None:
    """
    Periodically re-index changed sessions every N seconds.

    Runs as an asyncio background task in the API lifespan. Uses
    asyncio.to_thread() to avoid blocking the event loop, since
    sync_all_projects() does heavy file I/O + SQLite writes.

    The first run is skipped (startup indexer handles the initial sync).
    Shares _indexing_lock with startup indexer to prevent overlap.
    """
    import asyncio

    # Wait for initial index to complete before starting periodic runs
    while not _ready.is_set():
        await asyncio.sleep(1)

    logger.info("Periodic reindex started (interval=%ds)", interval_seconds)

    while True:
        await asyncio.sleep(interval_seconds)
        try:
            from .connection import get_writer_db

            conn = get_writer_db()
            stats = await asyncio.to_thread(sync_all_projects, conn)
            logger.info("Periodic reindex complete: %s", stats)
        except Exception as e:
            logger.warning("Periodic reindex failed: %s", e)
            continue
        if stats.get("status") == "already_running":
            # Titling commits on the writer connection the running sync is using
            continue
        try:
            from services.synced_titles import title_synced_sessions

            titled = await asyncio.to_thread(title_synced_sessions, conn)
            if titled:
                logger.info("Titled %d synced sessions", titled)
        except Exception as e:
            logger.warning("Synced session titling failed: %s", e)


def run_background_sync() -> None:
    """
    Run a full index sync in a background thread.

    Called during API startup to build/refresh the index without
    blocking request handling.
    """
    from .connection import get_writer_db

    try:
        logger.info("Starting background index sync...")
        conn = get_writer_db()
        stats = sync_all_projects(conn)
        logger.info("Background sync complete: %s", stats)
    except Exception as e:
        logger.error("Background sync failed: %s", e)
        # Still mark as ready so the API falls back to old code path
        _ready.set()
