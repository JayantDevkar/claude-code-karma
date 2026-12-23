# Show the name a user gave a session

Status: design and plan, reviewed by the feature-dev explorer, architect and reviewer; their findings are folded in (see Review). Branch `feat/session-user-names`, cut from `origin/main` (42a596b0). Paths are from the repo root.

## Why

A session named with `/rename` or `claude --name` still shows in Karma under a generated title, a slug or the start of its id. The person who named it cannot find it by the name they know.

## Decided with the user

- Order of names: **own name, own generated title, title inherited from a linked session, slug, short id**.
- The API sends a separate `session_name`; it is not merged into `session_titles`.
- Shown on: session cards, session page header and browser tab, command palette, live session lists, Works.
- Searching for the name finds the session.
- The latest name wins.
- URLs keep using slug or uuid, because names repeat. The slug stays as a small badge in the header.
- Out of scope: Claude Code's own `ai-title` entries.

## Facts this rests on

1. `sessions.session_name` exists since schema v33 and is indexed from the latest `agent-name` entry (`api/models/side_entries.py` `read_session_name`, `api/db/indexer.py:517`).
2. In 372 local transcripts with a name, every one has both `custom-title` and `agent-name`, always with the same final value. No subagent transcript has either.
3. `/rename` appends the entry to the transcript next to the command, so mtime and size change on a rename.
4. The transcript does not record who set the name. A name passed with `--name` by a script shows too. Accepted.
5. About half of the sessions in a real index have a name; almost none have a generated title.

## Approaches

| | What | Trade-off |
|---|---|---|
| A | Put the name first in `session_titles` | Least code. Loses which one is the user's; search scope, "Additional Titles" and the title store all mix them |
| **B (picked)** | A `session_name` field, put first by the existing display helpers | A few more lines per response builder. Clear meaning, no URL change |
| C | One server-computed `display_name` | Cleanest for clients, but moves logic that already lives in the frontend helpers and changes every surface |

## Design

### API

1. **Schema v34** (`api/db/schema.py`). Add `session_name` to `sessions_fts` and its three triggers. `_ensure_sessions_fts` treats the objects as stale when any is missing, when `PRAGMA table_info(sessions_fts)` lacks `session_name`, or when any trigger's `sqlite_master.sql` lacks it (an older Karma can put back a five-column trigger). It then runs one script: `BEGIN IMMEDIATE`, drop the triggers and the table, `_SESSIONS_FTS_SQL`, `rebuild`, `COMMIT`; it rolls back on error, so no other process sees a half-built index. The integrity check stays for the rest. This runs on every start, before the version check, so it also covers databases with missing triggers (#145). No transcript re-index. An older Karma can still open a v34 database.
2. **Name helper** (`api/models/side_entries.py`). `cached_session_name(path: Path | str | None) -> str | None` keeps `(mtime_ns, size, offset, name)` per path. Unchanged file: no read. Grown file: scan only the new complete lines. Smaller file: scan again from the start. `None` for no path or an unreadable file. Used wherever the name does not come from the database. Measured on a 92 MB transcript, a full scan is 98 ms on top of the 313 ms parse the live list already does per change.
3. **Fields** (`api/schemas.py`). `session_name: Optional[str]` on `SessionSummary` (so also `SessionDetail` and `SessionWithContext`) and on `LiveSessionSummary`.
4. **Lists.** Select `s.session_name` in each list query in `api/db/queries.py` that already selects `s.session_titles`, and pass it on in `routers/projects.py`, `sessions.py`, `agents.py`, `skills.py`, `tools.py` (`commands.py` passes the row through). `queries_shells_cron.py` is untouched. The JSONL fallbacks use the helper; `SessionMetadata` gets a `session_name`, filled for every row only when a search needs it (scope is not prompts), otherwise only for the page being returned.
5. **Detail.** `GET /sessions/{uuid}` reads the name from the transcript through the helper, so it is never behind the index.
6. **Live sessions.** `state_to_summary` takes the name from the helper with `state.transcript_path`; no transcript gives `None`. A rename shows on the next poll. Not in the 30 s stats cache.
7. **Linked sessions.** `_enrich_chain_titles` and `_enrich_chain_titles_by_slug` fill `chain_title` only for sessions with neither a name nor a title. The donor value is a sibling's name first, then a sibling's title. A sibling's name is never copied into `session_name`.
8. **Search.** `/sessions/all`: scope `titles` uses `{session_titles session_name} : <token>` per token; `both` picks the new column up by itself; `prompts` is unchanged. The project search picks it up by itself. `services/session_filter.py` and the project fallback match the name too, independently of the `if session_titles / elif title` branch. `_sanitize_fts_token` replaces `( ) " *` with a space instead of deleting them, so a name like `fix(auth)` is found by typing it.
9. **Works.** `_session_title` returns the name before the generated title. The Works page itself already shows the name from the Work record and does not read this field, so nothing changes on screen.

### Frontend

1. `getSessionDisplayName` and `sessionHasTitle` (`lib/utils.ts`) take `sessionName?: string | null` as a new last parameter and put it first in the result. `getSessionDisplayLabel` and `getSessionUrlIdentifier` do not change: they build URLs.
2. `getDisplayName` (`lib/utils/live-session-display.ts`) returns the name first; `LiveSessionsTerminal` and `HomeSessionsStrip` use it for their labels and keep their link code.
3. `SessionCard`, `GlobalSessionCard`: the live name, but only when `liveSession.session_id === session.uuid` (the live lookup matches by slug first, and resumed siblings share one), else `session.session_name`.
4. `ConversationHeader`: name as the title, slug badge kept, last breadcrumb shows the display name. Browser tab uses the name.
5. `ConversationOverview`: when a name takes the header, list all generated titles, not only the second onward.
6. `CommandPalette`: label uses the name; name, title and uuid are all in the item's `value`, so two sessions with one name stay separate items. Its link and recents id use slug or uuid prefix: today they use the slug alone, which gives `/null` for a session without one (most new sessions).
7. Search: `lib/search.ts` matches the name under the titles scope; the three live-list filters match the name as well as the slug.
8. Copies that would drop the field: `toSessionWithContext` and the two MCP pages.

### Known limits

- Cards, palette and search read the index, which refreshes every 300 s by default; the session page and live lists show a rename on the next poll.
- The browser tab takes the name at page load.
- The palette filters the newest 50 sessions, as today; the sessions page searches all of them.
- FTS matches word prefixes, as today.

### Errors and edge cases

- Missing or unreadable transcript, or no name: `None`, and the old order applies.
- Two sessions with one name: both show it; links stay distinct.
- Long names: the rows already truncate; checked in the browser.
- A name is user text: always rendered as text, never `{@html}`, and never in a URL.

## Not in this change

Tickets, plans, shells, cron, the chain view, archived prompts and agent-page parent links show a slug or short id and need their own API fields. `ai-title` is ignored as today.

## Found while building

- `/sessions` sent the API tokens that were already URL-encoded, so a name with a space, a slash or an accent was never found. Now decoded first.
- `getSessionDisplayLabel` used `??`, and some callers pass `''` for a missing slug, which linked to the project page. Now `||`.

## Plan

Each step: failing test first, then the code, then that test file.

1. Schema v34 and FTS guard. New `tests/test_schema_v34.py` (upgrade from v33 makes an existing name searchable, triggers missing, idempotent, transcripts not re-indexed); adjust `tests/test_schema_v33.py`, whose `DROP COLUMN session_name` fails while a trigger names the column; extend `tests/test_schema_fts.py` with a new table that has old triggers.
2. `cached_session_name` with tests for rename, half-written last line, file that shrank, no name and missing file.
3. Schemas, queries and routers for lists and detail. Extend `tests/api/test_sessions.py`, `test_projects.py`, `test_session_search_filters.py` and one agent, skill, command and tool list test. Search tests include `fix(auth)`, a hyphen, a space and a non-ASCII name on both the FTS and Python paths.
4. Chain titles. Tests for: named sibling, untitled sibling, own title kept.
5. Live sessions. Test: a rename appended to the transcript shows on the next call.
6. Works order. Extend `tests/api/test_works.py`.
7. Frontend helpers, types, copies and search. Extend `utils.test.ts`, `live-session-display.test.ts`; new title-scope search tests; a test that a name with a space and a slash never reaches a URL; a card test with two sessions sharing a slug. Types: `session_name?: string | null` on `SessionSummary`, `McpSessionSummary`, `LiveSessionSummary` and `FilterableSession`.
8. Frontend components.
9. Full checks: both API selections, vitest, `npm run check`, `npm run build`, ruff on changed files; exit codes, not summary lines.
10. Point the local dashboard (:5180, :8020) at this branch and check cards, header, tab, palette, live lists and search against real named sessions. Back up the database first.
11. PR to `main`. Made-up names only in tests and text; the repo is public.

## Review

Folded in: stale-trigger check and single-transaction rebuild (architect, explorer, reviewer); incremental name scan (reviewer); punctuation in search (reviewer); live name only for the same session (explorer); palette item identity (reviewer) and `/null` links (found while checking it); fallback reads limited (architect); index delay, tab title and palette limits written down (explorer). Not taken: rendering a new field on the Works page, because it already shows the name from the Work record.
