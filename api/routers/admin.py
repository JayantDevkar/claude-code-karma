"""
Admin endpoints for database maintenance.

These endpoints allow manual re-indexing and FTS rebuild without
needing to restart the API server or delete the database file.
"""

import logging

from fastapi import APIRouter, Depends

from routers.live_sessions import reject_cross_origin

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(reject_cross_origin)])


@router.post("/reindex")
def trigger_reindex(force: bool = False):
    """
    Trigger a re-index of all JSONL sessions into SQLite.

    Runs synchronously. For large installations, this may take
    several seconds. The incremental indexer only re-processes
    files whose mtime has changed.

    Query params:
        force: If true, reset all session mtimes to force a full re-parse.
               Use after changing classification logic or schema without
               bumping SCHEMA_VERSION.
    """
    from db.connection import get_writer_db
    from db.indexer import sync_all_projects

    try:
        conn = get_writer_db()
        if force:
            reset = conn.execute("UPDATE sessions SET jsonl_mtime = jsonl_mtime - 1").rowcount
            conn.commit()
            logger.info("Force reindex: reset mtime on %d sessions", reset)
        stats = sync_all_projects(conn)
        return {"status": "ok", "force": force, "stats": stats}
    except Exception as e:
        logger.error("Reindex failed: %s", e)
        return {"status": "error", "detail": str(e)}


@router.post("/rebuild-fts")
def rebuild_fts():
    """
    Rebuild the FTS5 full-text search index.

    Use this if search results seem stale or incorrect.
    Equivalent to: INSERT INTO sessions_fts(sessions_fts) VALUES('rebuild')
    """
    from db.connection import get_writer_db

    try:
        conn = get_writer_db()
        conn.execute("INSERT INTO sessions_fts(sessions_fts) VALUES('rebuild')")
        conn.commit()
        count = conn.execute("SELECT COUNT(*) FROM sessions_fts").fetchone()[0]
        return {"status": "ok", "fts_rows": count}
    except Exception as e:
        logger.error("FTS rebuild failed: %s", e)
        return {"status": "error", "detail": str(e)}


@router.post("/vacuum")
def vacuum_db():
    """
    Run VACUUM on the SQLite database to reclaim space and defragment.
    """
    from db.connection import get_writer_db

    try:
        conn = get_writer_db()
        conn.execute("VACUUM")
        return {"status": "ok"}
    except Exception as e:
        logger.error("VACUUM failed: %s", e)
        return {"status": "error", "detail": str(e)}


@router.post("/repair-github-urls")
def repair_github_urls():
    """
    Rewrite stale `/issues/N` URLs on GitHub tickets that are actually PRs.

    Background: in versions prior to v0.2.0, the ticket parser collapsed
    every GitHub URL — `/pull/N` included — to `/issues/N` when storing
    the canonical URL. The fix in v0.2.0 preserves the kind segment, but
    rows written by the old parser still point at `/issues/N` even when
    they refer to pull requests. The URL still resolves (GitHub redirects
    `/issues/N` to `/pull/N` when N is actually a PR), so links work —
    but the frontend's `githubKindFromUrl` helper sees `/issues/` and
    suppresses the PR badge.

    Detection: we can identify which `/issues/N` rows are actually PRs by
    looking at the cached `status` field. `MERGED` is unique to pull
    requests; issues only have `open` or `closed`. PRs that are still
    open or closed-unmerged can't be detected from status alone — those
    will self-heal the next time the user re-links them (the parser
    upserts with the corrected URL).

    Safe and idempotent. Reports the number of rows rewritten.
    """
    from db.connection import get_writer_db

    try:
        conn = get_writer_db()
        cur = conn.execute(
            """
            UPDATE tickets
               SET url = REPLACE(url, '/issues/', '/pull/')
             WHERE provider = 'github'
               AND url LIKE '%/issues/%'
               AND status = 'MERGED'
            """
        )
        conn.commit()
        rewritten = cur.rowcount
        logger.info("Repaired %d GitHub PR URLs (status=MERGED)", rewritten)
        return {"status": "ok", "rewritten": rewritten}
    except Exception as e:
        logger.error("repair-github-urls failed: %s", e)
        return {"status": "error", "detail": str(e)}
