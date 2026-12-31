# Claude Code Karma Setup

> Step-by-step guide for installing and configuring Claude Code Karma — a dashboard for monitoring and analyzing Claude Code sessions. Designed for both humans and AI agents (Claude Code, etc.).

---

## What You'll Get

Claude Code Karma installs in **4 progressive tiers**. Tier 1 alone is a read-only history viewer — it shows you what's already sitting in `~/.claude/projects/*.jsonl`. **Tier 2 is what makes it Karma:** live, real-time visibility into every session as it happens. That's the core feature and the reason this dashboard is worth having open instead of just reading JSONL files by hand. Tiers 3–4 are polish on top of that.

| Tier | Components | Dashboard Features | Installation Time |
|------|-----------|-------------------|-------------------|
| **1: Core Dashboard** | API + Frontend | Browse projects, view sessions, analytics, **`/tickets` page** (works empty) | ~5 min |
| **2: Live Monitoring** ⭐ | + Live Tracker Hook | Real-time session indicators, recently ended, Open Terminal button | +2 min |
| **3: Smart Titles** | + Title Generator Hook | Human-readable session names | +2 min |
| **4: Auto-Link Tickets** | + `link-ticket-to-session` skill, optional branch hook | Slash command + natural-language linking, optional auto-link from git branch name | +2 min |

⭐ = Karma's core feature — install through Tier 2 by default.

**Install through Tier 2 unless the user specifically asked only for historical browsing.** Tier 1 by itself doesn't do anything Tier 2 doesn't also do; Tier 2 just adds the live tracking on top. Tiers 3 and 4 are genuinely optional: Tier 3 auto-titles sessions, and Tier 4 only adds *workflows* for creating ticket links — the ticket pages themselves (`/tickets`, project Tickets tab, session Tickets section) all work in Tier 1, you can paste a URL on any session page without any hooks or skills installed.

---

## Prerequisites

Verify you have the required tools:

```bash
# Required
python3 --version    # 3.10+ (API requires 3.10; hook scripts alone run on 3.9+)
node --version       # 18+
npm --version        # 7+
git --version        # any version

# Required (must have Claude Code sessions)
ls ~/.claude/projects/    # Should show encoded project directories

# Optional (for smart titles via Claude Haiku)
claude --version     # Claude CLI (any version)
```

| Tool | Minimum | Required? | Why |
|------|---------|-----------|-----|
| Python (hooks) | 3.9+ | Yes | Hook scripts (Tiers 2-4) run fine on 3.9+ |
| Python (API) | 3.10+ | Yes | API backend uses newer type-hint syntax; crashes on import under 3.9 |
| Node.js | 18+ | Yes | Frontend build system |
| npm | 7+ | Yes | Frontend package manager |
| Git | Any | Yes | Clone repository |
| Claude Code | 2.1.19+ | For Tier 2 subagent tracking | Track subagent spawning |
| Claude CLI | Any | For Tier 3 smart titles | Generate titles via Haiku |

---

## Tier 1: Core Dashboard (Required)

### Step 1: Clone the Repository

**What:** Download the Claude Code Karma repository.
**Why:** Gets all components — API, frontend, and hook scripts — in one go.

```bash
git clone https://github.com/JayantDevkar/claude-code-karma.git
cd claude-code-karma
```

**Verify:**
```bash
ls api/main.py frontend/package.json hooks/live_session_tracker.py
```
All three files must exist.

> **Agent notes:** Confirm all three files exist. If `api/` or `frontend/` are empty, the clone may have failed — re-clone.

---

### Step 2: Start the API

**What:** Launch the FastAPI backend on port 8020.
**Why:** Parses Claude Code sessions and serves the REST API that the frontend consumes.

**Working directory:** `cd api`

**Install dependencies:**
```bash
# Option A: System Python (fastest)
pip install -e ".[dev]"
pip install -r requirements.txt

# Option B: Virtual environment (recommended for isolation)
python3 -m venv venv
source venv/bin/activate  # or: venv\Scripts\activate on Windows
pip install -e ".[dev]"
pip install -r requirements.txt
```

**Start the server:**
```bash
uvicorn main:app --reload --port 8020
```

**On first startup, the API will:**
1. Create `~/.claude_karma/` directory
2. Create `~/.claude_karma/metadata.db` (SQLite metadata index)
3. Start background thread to index all sessions from `~/.claude/projects/`
4. Become available at `http://localhost:8020`

**Verify:**
```bash
curl http://localhost:8020/health
```

Expected response:
```json
{
  "status": "healthy",
  "sqlite": {
    "ready": true,
    "db_size_kb": <number>,
    "session_count": <number>,
    "invocation_count": <number>,
    "fragmentation_pct": <number>,
    "last_sync": <timestamp|null>,
    "reindex_interval": 300
  }
}
```

The `session_count` should match the number of Claude Code sessions you have. If it's 0, ensure you have sessions in `~/.claude/projects/`.

> **Note:** `GET /` returns a simple liveness probe (`{"status": "ok", "service": "claude-code-karma-api"}`). Use `GET /health` for detailed SQLite stats.

**To disable SQLite** (slower but functional):
```bash
CLAUDE_KARMA_USE_SQLITE=false uvicorn main:app --reload --port 8020
```

> **Agent notes:** Check health endpoint returns `session_count > 0`. If 0, user may not have any Claude Code sessions yet. Ask them to create a test session first.

---

### Step 3: Start the Frontend

**What:** Launch the SvelteKit frontend on port 5180.
**Why:** Provides the web dashboard UI that connects to the API.

**In a second terminal**, run:

```bash
cd frontend

# Install dependencies
npm install

# Start the dev server
npm run dev
```

The frontend starts at **http://localhost:5180** and automatically connects to the API at `http://localhost:8020`.

The API address is fixed: the dashboard always calls `http://localhost:8020`. `PUBLIC_API_URL` has no effect.

**Verify:**
Open http://localhost:5180 in your browser. You should see the Claude Code Karma home page with navigation cards (Projects, Analytics, Agents, etc.).

> **Agent notes:** Confirm browser loads homepage. Check browser console for any errors. If CORS errors appear, verify API is running and accessible.

---

### Step 4: Verify Core Dashboard

**What:** Test that the dashboard works end-to-end.
**Why:** Ensures all core features are accessible before adding optional hooks.

**Working features at this point:**

| Feature | Route | Status |
|---------|-------|--------|
| Home page with navigation | `/` | Works |
| Browse all projects | `/projects` | Works |
| Project detail with sessions | `/projects/[name]` | Works |
| Session detail and conversation | `/projects/[name]/[session]` | Works |
| Session timeline | Session detail → Timeline | Works |
| Tool usage analytics | Session detail → Tools | Works |
| Agent usage analytics | `/agents` | Works |
| Skill usage analytics | `/skills` | Works |
| Analytics dashboard | `/analytics` | Works |
| Plans browser | `/plans` | Works |
| Hooks browser | `/hooks` | Works |
| Plugins browser | `/plugins` | Works |
| Tools browser | `/tools` | Works |
| Sessions browser | `/sessions` | Works |
| Tickets index | `/tickets` | Works (empty until you link) |
| Ticket detail | `/tickets/[provider]/[key]` | Works |
| Archived sessions | `/archived` | Works |
| About page | `/about` | Works |
| Settings management | `/settings` | Works |
| Command palette | Ctrl+K | Works |

**Features that require hooks (next tiers):**

| Feature | Missing Component |
|---------|-------------------|
| Live session indicators | Tier 2 hook |
| Recently ended sessions | Tier 2 hook |
| Human-readable titles | Tier 3 hook |
| Subagent tracking | Tier 2 hook |

**Quick test:**
1. Click "Projects" — you should see your Claude Code projects
2. Click a project — you should see sessions with stats
3. Click a session — you should see the conversation

> **Agent notes:** If any core feature fails, check API health (`curl http://localhost:8020/health`) and browser console for errors. Do NOT proceed to Tier 2 until core works.

**This is the read-only historical view.** It works, but it's not what Karma is for. Continue to Tier 2 below — it's the core feature: live session tracking as sessions actually run, not just a record of what already happened.

---

## Tier 2: Live Monitoring (Core Feature)

Adds real-time session tracking — see which Claude Code sessions are active, waiting, idle, or recently ended.

### Step 5: Install the Live Session Tracker Hook

**What:** Add a hook that tracks session state in real-time.
**Why:** Enables live indicators (green pulsing dots) and "Recently Ended" sessions on the dashboard.
**Requires:** Nothing additional running — writes directly to `~/.claude_karma/live-sessions/`.

**Install the script:**

Choose ONE method:

**Symlink (recommended for development):**
```bash
mkdir -p ~/.claude/hooks
ln -sf "$(cd hooks && pwd)/live_session_tracker.py" ~/.claude/hooks/live_session_tracker.py
chmod +x hooks/live_session_tracker.py
```

**Copy (for standalone installation):**
```bash
mkdir -p ~/.claude/hooks
cp hooks/live_session_tracker.py ~/.claude/hooks/
chmod +x ~/.claude/hooks/live_session_tracker.py
```

**Verify the script exists:**
```bash
ls -la ~/.claude/hooks/live_session_tracker.py
```

> **Agent notes:** Confirm symlink or copy succeeded. Script must be executable. Test with: `python3 ~/.claude/hooks/live_session_tracker.py < /dev/null` — a silent exit 0 is success, not a failure; the script prints nothing on a clean run.

---

### Step 6: Register Hook Events

**What:** Register the tracker to listen for Claude Code events.
**Why:** Tells Claude Code to call the tracker when sessions start, change state, or end.

The tracker needs **11 of Claude Code's hook events** registered in `~/.claude/settings.json`:

| Hook Event | Tracks |
|-----------|--------|
| `SessionStart` | New or resumed session |
| `UserPromptSubmit` | User submitted prompt, actively processing |
| `PostToolUse` | Tool completed |
| `Notification` | Waiting for user input |
| `PermissionRequest` | The call a session is stopped on, so the dashboard can say what it waits on |
| `Stop` | Agent finished |
| `StopFailure` | Turn ended by an API error or usage limit (shows the session as interrupted, with the reason) |
| `Interrupt` | User interrupted a turn (shows the session as stopped at once; requires Claude Code 2.1.335+) |
| `SubagentStart` | Subagent spawned (requires Claude Code 2.1.19+) |
| `SubagentStop` | Subagent finished (requires Claude Code 2.1.19+) |
| `SessionEnd` | Session terminated |

**Add this to `~/.claude/settings.json`:**

```json
{
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "Notification": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "PermissionRequest": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "StopFailure": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "Interrupt": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "SubagentStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "SubagentStop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "SessionEnd": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ]
  }
}
```

> **`PermissionRequest`:** the tracker records only the tool's name and a few safe parts of its input (a shell call's program name, never the command line; a file's name, never its folder; a description; the first question's text), and it does not change the session's state or print anything. If you already register `plan_approval.py` under `PermissionRequest`, keep that entry and add this one beside it. Without this entry Karma reads the session's transcript instead, and Claude Code writes a call there only once it is answered, so Karma usually cannot say what the session waits on.

> **Important:** Timeout values are in **seconds** for command hooks (`5` = 5 seconds, not milliseconds — `5000` would be 83 minutes). If you already have a `"hooks"` key in settings.json, merge these entries into it rather than overwriting.

**Verify:**
```bash
# Check settings.json was updated
grep -A2 '"SessionStart"' ~/.claude/settings.json

# Test the hook manually
echo '{"hook_event_name":"SessionStart","session_id":"test-123","cwd":"/tmp","transcript_path":"/tmp/test.jsonl"}' \
  | python3 ~/.claude/hooks/live_session_tracker.py

# Check state file was written
ls ~/.claude_karma/live-sessions/
```

> **Agent notes:** Confirm settings.json has all 11 events. Test manual invocation — should not error. Check live-sessions directory exists after test.

---

### Step 7: Verify Live Tracking

**What:** Confirm the tracker is working in real-time.
**Why:** Live indicators won't show up unless the tracker is being called by Claude Code.

**Headless/agent verification (no live Claude Code session required) — do this first:** this is the only method that works in a sandbox, CI, or any environment without an interactive Claude Code session.
```bash
# Fire a synthetic SessionStart event and confirm it flows through the whole pipeline
echo '{"hook_event_name":"SessionStart","session_id":"verify-1","cwd":"'"$PWD"'","transcript_path":"/tmp/verify.jsonl"}' \
  | python3 ~/.claude/hooks/live_session_tracker.py
ls ~/.claude_karma/live-sessions/
curl -s http://localhost:8020/live-sessions | python3 -m json.tool
```
A working pipeline shows the state file created and the session appearing in the API response.

**Interactive verification (real usage on your actual machine):**
1. Start a new Claude Code session (or resume an existing one)
2. Check for state file: `ls ~/.claude_karma/live-sessions/`
3. Refresh the dashboard at http://localhost:5180
4. You should see a "Live Sessions" section on the home page
5. Active sessions should have a green pulsing indicator

**If live sessions don't appear:**
```bash
# 1. Verify hook is registered
python3 -c "import json; d=json.load(open('$HOME/.claude/settings.json')); print('SessionStart' in d.get('hooks',{}))"

# 2. Check state files are being created
watch -n1 'ls -la ~/.claude_karma/live-sessions/'

# 3. Verify API is reading the state files
curl http://localhost:8020/live-sessions 2>/dev/null | python3 -m json.tool
```

> **Agent notes:** In a headless/sandboxed/CI environment, use the synthetic-event test above — there's no live Claude Code session to wait for. On a real machine with no live sessions appearing, check: 1) hook is in settings.json, 2) Claude Code is actually running, 3) state files in ~/.claude_karma/live-sessions/ are being created/updated.

**Note:** SubagentStart and SubagentStop events require Claude Code 2.1.19+. On older versions, subagent tracking won't work, but everything else will.

### Open Terminal Button (comes free with Tier 2)

Once the tracker hook is installed, live sessions show a `>_` button (session page, home strip, `/sessions`) that raises the terminal window the session runs in. No extra setup — the hook captures the terminal identity, and the local API shells out to the OS window manager.

| Terminal | Focus behavior |
|----------|----------------|
| macOS Terminal.app / iTerm2 | Exact window and tab |
| tmux (any OS) | Exact pane |
| Other macOS terminals (WezTerm, kitty, Ghostty, …) | App raised, not the specific tab |
| Linux (X11) | Exact window via `xdotool` or `wmctrl` (install one) |
| Wayland / remote sessions | Not supported |

**macOS permission:** the first click may trigger an Automation prompt ("Python"/your API process wants to control "Terminal"). If it was denied, the button reports `failed` — re-enable under **System Settings → Privacy & Security → Automation**.

Sessions started before this feature gain the button automatically after their next activity (the hook backfills terminal identity on any event). Details: [docs/feature/open-terminal/spec.md](./docs/feature/open-terminal/spec.md).

### Karma Link in Your Status Line (optional)

Every session also gets a short link back to its Karma page: `http://localhost:5180/s/<8-char-id>`, which opens straight to that session's timeline. The link itself (`karma <short-id>`, or pasting the URL) needs only Tier 1 — it just reads Claude Code's own session files. Auto-detecting *which* session you're currently in needs Tier 2's live tracking, since that's what records which terminal each session runs in:

- **From any terminal:** `scripts/karma` opens a specific session with `karma <short-id>` (Tier 1 is enough), or auto-detects the session on your current tty with plain `karma` (needs Tier 2). Symlink it onto your PATH once: `ln -s "$(pwd)/scripts/karma" /usr/local/bin/karma`.
- **Always visible, in your status line:** unlike the hooks above, Karma does **not** touch your `statusLine` for you — it's a personal, global Claude Code setting shared across every project, so only you should decide what goes into it. [`scripts/example-karma-statusline.py`](./scripts/example-karma-statusline.py) is a copy-from reference, not an installer:

  - No status line yet? Point `statusLine.command` straight at it:

    ```json
    {
      "statusLine": {
        "type": "command",
        "command": "python3 /path/to/claude-code-karma/scripts/example-karma-statusline.py"
      }
    }
    ```

  - Already have a custom status line script? Copy the `karma_segment()` function into it instead of overwriting what you have.

The link looks different depending on your terminal:

| Terminal | What you see |
|----------|--------------|
| iTerm2, WezTerm, Kitty, Ghostty | A real clickable link — "see this in karma?", url hidden underneath it (Cmd+click) |
| Apple Terminal.app | The label plus the plain url, both visible — a plain click does nothing here; try Cmd+double-click or right-click the url and choose "Open URL" (Terminal.app has never implemented OSC 8, the standard that lets a label hide a different url; no setting fixes this) |

**Prerequisite:** the link only opens something if Karma is reachable when you click it — either the servers are running (`npm run dev` or the desktop launcher), or the desktop app's autostart-at-login is on. Neither running means a blank page or browser error, not a bug.

---

## Desktop App (macOS & Windows, Recommended)

Do this once Tier 1 works. It removes the two-terminal ritual: Karma gets a
desktop icon that starts both servers itself, and optionally starts them at
login so the dashboard is simply always there.

Linux is not supported yet — keep starting the servers manually.

### Step A: Install

**From the dashboard (humans):** open **Settings → Desktop App → Install**.

**From the command line (agents and automation):**

```bash
# From the repository root — installs the icon and pins it to the Dock
python3 scripts/install_karma_app.py --dock
```

| Flag | Effect |
|------|--------|
| _(none)_ | macOS: `/Applications/Karma.app`. Windows: a Desktop shortcut. |
| `--dock` | macOS only: pin it to the Dock, replacing any older Karma tile. |
| `--autostart` | Start the servers at login (launchd / Startup folder). |
| `--no-autostart` | Stop starting at login, leaving the icon in place. |
| `--user` | macOS only: install to `~/Applications` when `/Applications` is not writable. |
| `--uninstall` | Remove the app, its Dock tile and any login item. |

> `--dock` and `--autostart` do **not** combine: with autostart on the servers
> already come up at login, so the launcher is never clicked and is left
> unpinned (you pin the browser-installed Karma instead). Passing both pins
> nothing — `--autostart` wins. Enable autostart on its own, and only after
> asking the user (see the note below).

Nothing is hardcoded — the repo location comes from the script's own path and a
Python interpreter is discovered on the machine, so a clone anywhere works.

### Step B: Verify

```bash
# Stop both servers first, then:
python3 scripts/karma_desktop/launcher.py --no-open
# Expect: "OK: Karma is ready at http://localhost:5180"
```

Then click the icon. The launcher serves a production build of the frontend.
The first launch, and the first launch after frontend changes are pulled,
builds it (about half a minute) with a desktop notification while it works;
later launches open the dashboard right away. Add `--dev` to the launcher
command to use the Vite dev server instead.

> **Agent notes:** Installing the icon is safe to do on your own. Autostart is
> **a decision for the user — ask before enabling it, do not enable it by
> default.** It trades ~200–250 MB of idle memory for the dashboard always
> being up at `http://localhost:5180` after any reboot, with no icon to click.
> If the user says yes, add `--autostart`; then tell them macOS notifies them a
> background item was added (System Settings → General → Login Items) — it is
> opt-out, not a blocking prompt — and Windows adds a Startup entry silently.
> It is reversible any time from **Settings → Desktop App** or with
> `--no-autostart`.

**Turning autostart off later:**

```bash
python3 scripts/install_karma_app.py --no-autostart
```

or flip the switch in **Settings → Desktop App**. Either removes the login
item. The dashboard toggle reflects whether the item is *installed*, not
whether the OS currently has it enabled: disabling it in **macOS Login Items**
or **Windows Task Manager → Startup** leaves the file on disk (the OS records
the disable elsewhere), so the toggle still reads on. To be certain it's gone,
disable it from those system settings or use `--no-autostart` / the Remove
button. Servers already running keep running; disabling only stops the *next*
login.

### Step C: Optional — install as a browser app

With the servers running, Chrome's address bar offers **Install app**. That
gives Karma its own window and icon.

Worth understanding: a browser-installed app is **only a window**. It cannot
start the servers — no web page can spawn local processes. It works on its own
only when `--autostart` is enabled, or when you launch via the desktop icon
above.

---

## Tier 3: Smart Titles (Optional)

Adds human-readable session titles (e.g., "Refactor auth middleware" instead of "serene-meandering-scott").

### Step 8: Install the Session Title Generator Hook

**What:** Add a hook that generates titles when sessions end.
**Why:** Makes session cards easier to scan — titles summarize what was accomplished.
**Requires:** The API must be running (this hook POSTs titles to `/sessions/{uuid}/title`).

**Title generation priority:**
1. Most recent git commit message during the session (free, no LLM)
2. Claude Haiku via `claude -p` CLI (requires Claude CLI installed)
3. Truncated initial user prompt (fallback)

**Install the script:**

**Symlink:**
```bash
ln -sf "$(cd hooks && pwd)/session_title_generator.py" ~/.claude/hooks/session_title_generator.py
chmod +x hooks/session_title_generator.py
```

**Copy:**
```bash
cp hooks/session_title_generator.py ~/.claude/hooks/
chmod +x ~/.claude/hooks/session_title_generator.py
```

**Verify:**
```bash
ls -la ~/.claude/hooks/session_title_generator.py
```

> **Agent notes:** Confirm script exists and is executable. API must be running for this to work.

---

### Step 9: Register Hook Event

**What:** Register the title generator for `SessionEnd` event.
**Why:** Titles are generated only after a session ends, so we listen for that one event.

**Add this to `~/.claude/settings.json`** (under `"SessionEnd"` if it already exists from Tier 2):

```json
{
  "hooks": {
    "SessionEnd": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/session_title_generator.py",
            "timeout": 15
          }
        ]
      }
    ]
  }
}
```

If you have Tier 2 live tracker, your `SessionEnd` should now have TWO entries:
```json
{
  "hooks": {
    "SessionEnd": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      },
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/session_title_generator.py",
            "timeout": 15
          }
        ]
      }
    ]
  }
}
```

**Verify:**
```bash
# Check both SessionEnd entries exist
grep -A15 '"SessionEnd"' ~/.claude/settings.json
```

> **Agent notes:** Settings.json should have SessionEnd with BOTH hooks if using Tier 2+3. Timeout is 15000ms (15 seconds) for title gen since it may call Claude Haiku.

---

### Step 10: Verify Title Generation and Backfill

**What:** Test that titles are generated, and optionally create titles for existing sessions.
**Why:** Ensures feature is working and provides titles for sessions before the hook was installed.

**Test (after ending a Claude Code session):**
```bash
# After a session ends, check for title
curl http://localhost:8020/projects | python3 -c "
import sys, json
for p in json.load(sys.stdin)['projects']:
    for s in p.get('recent_sessions', []):
        print(f'{s.get(\"title\", \"NO TITLE\")} — {s[\"slug\"]}')" 2>/dev/null
```

**Backfill existing sessions:**
```bash
cd api
python3 scripts/backfill_titles.py
```

This generates titles for all sessions created before the hook was installed. Requires:
- API running
- Claude CLI available (for Haiku titles)

**Verify backfill:**
```bash
# Check project detail for newly titled sessions
curl http://localhost:8020/projects/YOUR-PROJECT-NAME | python3 -m json.tool | grep -A2 '"title"'
```

> **Agent notes:** If backfill fails, check: 1) API is running, 2) Claude CLI is installed (`which claude`), 3) API has permission to read sessions. Backfill is optional; it's fine if some sessions have no title.

---

## Tier 4: Auto-Link Tickets (Optional)

> Tier 4 adds **workflows** for linking sessions to tickets — a slash command/skill and an optional auto-detect hook. The Tickets page and related UI (`/tickets`, project Tickets tab, session Tickets section) are part of Tier 1 and work without any of Tier 4 installed. You can already paste a URL on a session page and link it. Tier 4 just makes it more ergonomic.

Links Claude Code sessions to tickets in Linear / Jira / GitHub Issues, so the karma dashboard can show "what work was done for ticket X" across sessions.

**What Tier 4 adds:**

- A `/link-ticket-to-session` **slash command / skill** that uses your existing Linear / Atlassian / GitHub MCP server (if installed) to fetch the ticket title at link time
- An **opt-in `SessionStart` hook** that auto-links when the current git branch matches a configured pattern (e.g. `feat/LINEAR-123-foo`)

**Architecture:**

- Karma is read-only — it never writes to Linear/Jira/GitHub.
- Metadata (title, status) comes from the agent's MCP servers, not from karma's backend, so karma never needs provider credentials.
- The skill works **without** any MCP — the link is created either way; without an MCP installed, the cached title/status is just blank until refreshed.
- The skill honors a `KARMA_API_URL` env var for users running the API on a non-default port or remote host. Default fallback: `http://localhost:8020`. A host name other than `localhost` must also be in the API's `CLAUDE_KARMA_ALLOWED_HOSTS`.

### Step 11: Install the Skill (Recommended)

**What:** Adds the `link-ticket-to-session` skill so you can link the current session — either by typing `/link-ticket-to-session <ref>` explicitly, or by asking the agent in natural language ("link this session to LINEAR-123"). The skill's instructions tell the agent to fetch the title via your installed MCP server (Linear/Jira/GitHub) and POST the link to karma.

Skills are directory-shaped artifacts under `~/.claude/skills/<skill-name>/SKILL.md`.

**Symlink (recommended for development):**

```bash
mkdir -p ~/.claude/skills
ln -sf "$(cd skills/link-ticket-to-session && pwd)" ~/.claude/skills/link-ticket-to-session
```

**Copy (for standalone installation):**

```bash
mkdir -p ~/.claude/skills
cp -R skills/link-ticket-to-session ~/.claude/skills/
```

**Verify** by starting any Claude Code session and typing `/link-ticket-to-session https://linear.app/.../issue/ABC-123`. The agent should fetch the title via your Linear MCP (if installed) and POST the link to karma. You should also be able to phrase it naturally — e.g. "link this session to LINEAR-123" — and the agent should reach for the same skill.

**No MCP installed?** That's fine. The skill posts the link to karma regardless. The cached title/status will just be empty — you can still see the linked session under the ticket on the dashboard, and you can refresh the metadata later via `PUT /tickets/{provider}/{key}`.

**Custom karma URL?** If your API runs on a non-default port or a remote host, set `KARMA_API_URL` in your shell or in `~/.claude/settings.json` env (e.g. `KARMA_API_URL=http://karma.internal:9000`). The skill reads it on each invocation. The API refuses a host it does not know, so also start it with that name allowed: `CLAUDE_KARMA_ALLOWED_HOSTS='["karma.internal"]'`.

**Note:** The skill's `description` is intentionally narrow so it only fires on explicit linking requests. Casual mentions of a ticket key in conversation will NOT auto-trigger the skill.

### Step 12: Enable Branch-Name Auto-Detection (Optional)

**What:** A `SessionStart` hook that watches the git branch and auto-links the session when the branch name matches a configured pattern.

**Why:** Zero-friction linking when your team's branch convention encodes ticket keys (e.g., `feat/LINEAR-123-fix-login`).

**Install the script:**

```bash
ln -sf "$(cd hooks && pwd)/ticket_branch_detector.py" ~/.claude/hooks/ticket_branch_detector.py
chmod +x hooks/ticket_branch_detector.py
```

**Configure the patterns** in `~/.claude_karma/config.json`:

```json
{
  "branch_detect_enabled": true,
  "ticket_branch_patterns": [
    { "regex": "(?P<key>[A-Z][A-Z0-9_]+-\\d+)", "provider": "linear" }
  ]
}
```

- `branch_detect_enabled` is `false` by default — set it to `true` to opt in.
- `regex` is a Python regex. If it has a `key` named group, that group's match is used as the ticket key; otherwise the entire match is used.
- `provider` must be `linear`, `jira`, or `github`.

**Register the hook** in `~/.claude/settings.json` under `hooks.SessionStart` (alongside `live_session_tracker.py` if you installed Tier 2):

```json
{
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          { "type": "command", "command": "python3 ~/.claude/hooks/ticket_branch_detector.py" }
        ]
      }
    ]
  }
}
```

The hook is silent on every failure (no git, no match, karma unreachable) — it never blocks `SessionStart`. Errors land in `~/.claude_karma/logs/ticket_branch_detector.log`.

### Step 13: Verify Tier 4

**Skill verification:**

1. Start any Claude Code session
2. Type `/link-ticket-to-session https://linear.app/.../issue/ABC-123` (substitute a real ticket from your provider)
3. The agent should respond with a one-line confirmation like
   `Linked session to LINEAR-123 (Fix login bug) — open at https://linear.app/...`
4. Refresh the karma dashboard → the session page should show the ticket in the Tickets section, and `/tickets` should list it

**Branch-detect verification:**

1. Create or check out a branch matching your pattern (e.g. `feat/LINEAR-123-test`)
2. Start a new Claude Code session in that working directory
3. After `SessionStart` fires, hit `curl http://localhost:8020/sessions/<session-uuid>/tickets` — you should see a link with `"link_source":"branch"`
4. Errors during detection land in `~/.claude_karma/logs/ticket_branch_detector.log` (silent on success)

> **Agent notes:** If the skill is installed but doesn't trigger, ensure `~/.claude/skills/link-ticket-to-session/SKILL.md` exists and is readable. If the branch hook doesn't link, check the log file and confirm `branch_detect_enabled: true` in the config.

---

## Multiple Machines (Optional)

Karma can show sessions from several computers in one dashboard. Karma does **not** sync anything itself: use any tool you like (Syncthing, OneDrive, Dropbox, rsync, a network share) to copy each other machine's `~/.claude` dir somewhere on the machine running Karma, then list those copies as *extra roots*.

### Step M1: Sync the Other Machine's `~/.claude`

Only `projects/` is required. Also syncing `todos/`, `tasks/`, `debug/` and `file-history/` lets session pages show those too. Sync one way (other machine → this one); Karma never writes into an extra root.

### Step M2: Register the Copies

Create `~/.claude_karma/extra-roots.json` (or set `CLAUDE_KARMA_EXTRA_ROOTS` to the same JSON):

```json
[
  {
    "name": "laptop",
    "path": "D:/Sync/laptop/.claude",
    "path_map": { "/home/me/code": "C:/Users/me/code" },
    "project_map": { "-home-me-scratch": "C--Users-me-code-playground" },
    "match_by_name": false,
    "auto_titles": false
  }
]
```

Only `path` is required. `name` (letters, digits, `._-`) identifies that machine; it defaults to the name of the folder containing `.claude` (`laptop` above). A root that is a file, duplicates another root's path, or overlaps this machine's own `~/.claude` is ignored with a warning; a path that does not exist yet (drive unmounted, sync paused) is kept. If the file or `CLAUDE_KARMA_EXTRA_ROOTS` fails to parse, Karma keeps the last roots it loaded and skips the "removed root" cleanup until it parses again. While any entry is ignored, that cleanup is skipped too, so a typo never deletes a root's sessions.

**Titles.** The session title hook runs on the machine that ran the session, where no Karma API listens, so synced sessions arrive untitled. With `"auto_titles": true` Karma titles that root's sessions itself through Haiku once they end cleanly: usually one call per session, at most three when a call gives no title, through this machine's `claude` login, only sessions that ended in the last 24 hours, checked after each re-index. Older sessions are titled only by hand: `python api/scripts/backfill_titles.py --synced --dry-run` lists them, drop `--dry-run` to title them (`--limit N` caps the cost).

### Step M3: How Sessions Are Matched to Projects

Each project dir from another machine joins a local project by the first rule that matches:

| Order | Rule | Needs |
|-------|------|-------|
| 1 | `project_map`: explicit `{remote dir: local dir}` | Config |
| 2 | Same git remote + subdir, read from a `karma-project.json` sidecar | Sidecar on the other machine (below) |
| 3 | `path_map` prefix rewrite of the remote project path | Config |
| 4 | Same encoded dir name (identical path on both machines) | Nothing |
| 5 | Exactly one local project with the same folder name (`"match_by_name": true`, off by default) | Nothing |

Unmatched dirs show as their own project. Sessions from other machines carry a badge with the root's name. Rule 5 is a guess: a remote `api` or `web` folder would silently join whichever local project shares the name, so turn it on only for a root whose projects you know.

`path_map` prefixes are case-insensitive for Windows paths (drive letter or UNC) and case-sensitive otherwise.

**Sidecars** make matching exact. A machine that runs Karma with at least one extra root configured writes one into each local git project's dir (one with an `origin` remote) on every index pass. A machine without extra roots never writes into `~/.claude/projects`; install the `project_identity.py` hook there instead (see [Hook Configuration Reference](#hook-configuration-reference)). Machines with neither fall back to rules 1 and 3–5.

### Step M4: Verify

```bash
curl -s -X POST "http://localhost:8020/extra-roots/refresh" | python3 -m json.tool
```

`GET /extra-roots` returns the same without rescanning. Both answer only from this machine.

Each project dir lists `project_encoded_name` and `matched_by`. A full re-index runs every `CLAUDE_KARMA_REINDEX_INTERVAL_SECONDS` (default 300); restart the API to pick up a new root at once.

---

## Hook Configuration Reference

### Complete Configuration (All Tiers)

The full `~/.claude/settings.json` for Tier 2 + 3:

```json
{
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "Notification": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "PermissionRequest": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "StopFailure": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "Interrupt": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "SubagentStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "SubagentStop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      }
    ],
    "SessionEnd": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/live_session_tracker.py",
            "timeout": 5
          }
        ]
      },
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/session_title_generator.py",
            "timeout": 15
          }
        ]
      }
    ]
  }
}
```

### Tier 2 Only (Live Tracking)

If you only want live tracking without title generation, use the same configuration as [Step 6](#step-6-register-hook-events) — omit the `session_title_generator.py` entry from `SessionEnd`.

### Tier 4 Addition (Branch Detector)

If you installed the branch detector hook in Tier 4, add it to `SessionStart` alongside `live_session_tracker.py`:

```json
"SessionStart": [
  {
    "hooks": [
      {
        "type": "command",
        "command": "python3 ~/.claude/hooks/live_session_tracker.py",
        "timeout": 5
      },
      {
        "type": "command",
        "command": "python3 ~/.claude/hooks/ticket_branch_detector.py"
      }
    ]
  }
]
```

The branch detector has no timeout entry because it self-times-out at 2 seconds and is silent on every failure.

### Project Identity Sidecar (Multiple Machines)

`project_identity.py` writes `karma-project.json` (normalized git remote, subdir within the repo, project path) into the session's project dir on each session start. The file records which repository a project dir belongs to, independent of where the repo lives on disk; tools that read synced copies of `~/.claude` from several machines can use it to match the same project across different paths. The hook writes nothing else.

It writes only into the project dir Claude Code made for the current working directory. A session resumed or compacted after a `cd` into another repo gets no sidecar in its start dir's project dir, and a sidecar an older version wrote there is removed on the next session start in that dir.

```bash
ln -sf "$(cd hooks && pwd)/project_identity.py" ~/.claude/hooks/project_identity.py
```

```json
"SessionStart": [
  {
    "hooks": [
      {
        "type": "command",
        "command": "python3 ~/.claude/hooks/project_identity.py",
        "timeout": 10
      }
    ]
  }
]
```

Like the branch detector, it is silent on every failure; each of its two git calls self-times-out at 2 seconds (4 seconds worst case), so the 10-second timeout is a safety net. It only writes when the identity changed, and only into the project dir Claude Code made for the session's cwd.

Two things to know about the sidecar's lifecycle:

- The hook removes a sidecar only when its `project_path` belongs to another dir. If the `origin` remote is later removed (or the directory stops being a git checkout), the hook writes nothing and the existing `karma-project.json` stays as it was. Delete it by hand if the stale identity matters.
- The hook compares only `git_identity`, `subdir` and `project_path`. When any of those changed, it rewrites the whole file, so any extra keys another tool added are lost.

### Removing a Hook

To remove a hook after installation:

| Hook | Action |
|------|--------|
| Live tracker | Delete all `live_session_tracker.py` entries from `"hooks"` in settings.json |
| Title generator | Delete the `session_title_generator.py` entry from `"SessionEnd"` |
| Branch detector | Delete the `ticket_branch_detector.py` entry from `"SessionStart"`, or just set `"branch_detect_enabled": false` in `~/.claude_karma/config.json` to keep the hook installed but inert |
| Project identity | Delete the `project_identity.py` entry from `"SessionStart"`. Existing `karma-project.json` files stay in place; delete them by hand if you no longer want them |

Then optionally clean up the script:
```bash
rm ~/.claude/hooks/live_session_tracker.py    # or
rm ~/.claude/hooks/session_title_generator.py
```

---

## Environment Variables Reference

### API (Python/FastAPI)

All variables use the `CLAUDE_KARMA_` prefix. Set via shell, `.env` file in `api/`, or export:

```bash
# Start with custom settings
CLAUDE_KARMA_LOG_LEVEL=DEBUG uvicorn main:app --reload --port 8020
```

**Core:**

| Variable | Default | Description |
|----------|---------|-------------|
| `CLAUDE_KARMA_CLAUDE_BASE` | `~/.claude` | Base directory for Claude Code data |
| `CLAUDE_KARMA_EXTRA_ROOTS` | `[]` | JSON list of other machines' synced `~/.claude` dirs (see [Multiple Machines](#multiple-machines-optional)) |
| `CLAUDE_KARMA_USE_SQLITE` | `true` | Enable SQLite index (`false` = JSONL-only mode) |
| `CLAUDE_KARMA_LOG_LEVEL` | `INFO` | Logging level (DEBUG, INFO, WARNING, ERROR) |

**Cache Durations (seconds):**

| Variable | Default | Description |
|----------|---------|-------------|
| `CLAUDE_KARMA_CACHE_PROJECTS_LIST` | `30` | Projects list |
| `CLAUDE_KARMA_CACHE_PROJECT_DETAIL` | `60` | Project details |
| `CLAUDE_KARMA_CACHE_SESSION_DETAIL` | `60` | Session details |
| `CLAUDE_KARMA_CACHE_FILE_ACTIVITY` | `300` | File activity |
| `CLAUDE_KARMA_CACHE_ANALYTICS` | `120` | Analytics data |
| `CLAUDE_KARMA_CACHE_AGENTS_LIST` | `30` | Agents list |
| `CLAUDE_KARMA_CACHE_AGENTS_DETAIL` | `60` | Agent details |
| `CLAUDE_KARMA_CACHE_SKILLS_LIST` | `30` | Skills list |
| `CLAUDE_KARMA_CACHE_SKILLS_DETAIL` | `60` | Skill details |
| `CLAUDE_KARMA_CACHE_LIVE_SESSIONS` | `5` | Live sessions (short for real-time) |
| `CLAUDE_KARMA_CACHE_AGENT_USAGE` | `300` | Agent usage analytics |
| `CLAUDE_KARMA_CACHE_AGENT_USAGE_REVALIDATE` | `600` | Stale-while-revalidate for agent usage |

**File Size Limits:**

| Variable | Default | Description |
|----------|---------|-------------|
| `CLAUDE_KARMA_MAX_AGENT_SIZE` | `100000` | Max agent markdown size (bytes) |
| `CLAUDE_KARMA_MAX_SKILL_SIZE` | `1000000` | Max skill file size (bytes) |

**SQLite & Background Tasks:**

| Variable | Default | Description |
|----------|---------|-------------|
| `CLAUDE_KARMA_REINDEX_INTERVAL_SECONDS` | `300` | Seconds between periodic SQLite re-index runs (0 to disable) |
| `CLAUDE_KARMA_RECONCILER_ENABLED` | `true` | Enable live session reconciler background task |
| `CLAUDE_KARMA_RECONCILER_CHECK_INTERVAL` | `60` | Seconds between reconciler checks |
| `CLAUDE_KARMA_RECONCILER_IDLE_THRESHOLD` | `120` | Seconds of idle before considering reconciliation |

**CORS & Production:**

| Variable | Default | Description |
|----------|---------|-------------|
| `CLAUDE_KARMA_CORS_ORIGINS` | `["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:5180", "http://127.0.0.1:5180", "http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3001", "http://127.0.0.1:3001"]` | CORS allowed origins (JSON array); writes from any other web origin are refused. List exact origins; do not use `["*"]`: it lets any website you visit read everything Karma serves, `env` values from your settings included, and the dashboard's own writes are then refused |
| `CLAUDE_KARMA_ALLOWED_HOSTS` | `[]` | Extra host names (JSON array) that may address the API and the dashboard; `localhost`, `127.0.0.1` and `[::1]` always may (see [Another Host Name](#another-host-name)) |
| `CLAUDE_KARMA_RC_TRUSTED_ORIGINS` | `["http://localhost:5180", "http://127.0.0.1:5180"]` | Dashboard origins (JSON array) that may save Claude Code settings, write agents and skills, toggle Remote Control and continue a Work |
| `CLAUDE_KARMA_CORS_ALLOW_CREDENTIALS` | `true` | Allow credentials in CORS |
| `CLAUDE_KARMA_CORS_ALLOW_METHODS` | `["GET","POST","PUT","DELETE","OPTIONS"]` | Allowed HTTP methods |
| `CLAUDE_KARMA_CORS_ALLOW_HEADERS` | `["Content-Type","Authorization","X-Karma-RC","X-Karma-Works","X-Karma-Dashboard"]` | Allowed request headers; keep the `X-Karma-*` ones, which the dashboard sends with its writes |

#### Another Host Name

Karma answers only to `localhost`, `127.0.0.1` and `[::1]`; any other name gets a 403 that names the setting. To open the dashboard as, say, `http://karma.lan:5180`:

1. Add `::1 karma.lan` to your hosts file. The dashboard that the desktop launcher starts listens on `::1` only, so a `127.0.0.1` line does not reach it.
2. In `api/.env`, for the API. Each origin list replaces its default, so keep the `localhost` entries:

   ```bash
   CLAUDE_KARMA_ALLOWED_HOSTS='["karma.lan"]'
   CLAUDE_KARMA_CORS_ORIGINS='["http://localhost:5180","http://127.0.0.1:5180","http://karma.lan:5180"]'
   # Only to save settings from that address; this also lets it toggle Remote Control
   CLAUDE_KARMA_RC_TRUSTED_ORIGINS='["http://localhost:5180","http://127.0.0.1:5180","http://karma.lan:5180"]'
   ```

3. In `~/.zprofile`, for the dashboard, which does not read `api/.env`:

   ```bash
   export CLAUDE_KARMA_ALLOWED_HOSTS='["karma.lan"]'
   ```

4. Restart both servers together. `npm run dev` has a host check of its own: also add the name to `server.allowedHosts` in `frontend/vite.config.ts`.

This works only in a browser on the same machine, because the page itself calls the API at `localhost:8020`.

### Frontend (SvelteKit)

| Variable | Default | Description |
|----------|---------|-------------|
| `CLAUDE_KARMA_ALLOWED_HOSTS` | `[]` | Extra host names the dashboard answers to, as a JSON array (see [Another Host Name](#another-host-name)) |

The API address is fixed at `http://localhost:8020`; `PUBLIC_API_URL` has no effect.

### Hook Scripts

| Variable | Default | Used By | Description |
|----------|---------|---------|-------------|
| `CLAUDE_KARMA_API` | `http://localhost:8020` | Title generator, branch detector | API base URL for POSTing titles and ticket links. A host other than `localhost`, `127.0.0.1` or `[::1]` must also be in `CLAUDE_KARMA_ALLOWED_HOSTS` on the API; if the API refuses it, the title is not saved and the title hook reports nothing (the branch detector writes to its log) |

---

## Directory Structure

### Claude Code Karma Creates

```
~/.claude_karma/
  metadata.db              # SQLite metadata index (auto-created)
  metadata.db-wal          # SQLite WAL journal (auto-managed)
  metadata.db-shm          # SQLite shared memory (auto-managed)
  live-sessions/           # Live session state (created by Tier 2 hook)
    {slug}.json            # One per active session
```

### Claude Code Data (Read by Claude Code Karma)

```
~/.claude/
  projects/                # Encoded project directories
    {encoded-path}/        # One per project (e.g., -Users-me-repo)
      {uuid}.jsonl         # Session transcripts
      {uuid}/
        subagents/         # Subagent sessions
          agent-{id}.jsonl
        tool-results/      # Tool output
          toolu_{id}.txt
  hooks/                   # Hook scripts (installed in Tiers 2-3)
    live_session_tracker.py
    session_title_generator.py
  settings.json            # Claude Code config (hooks registered here)
```

### Repository Structure

```
claude-code-karma/
  api/                     # FastAPI backend (Python)
  frontend/                # SvelteKit frontend (Svelte 5)
  captain-hook/            # Hook type definitions (Python)
  hooks/                   # Hook script source
    live_session_tracker.py
    session_title_generator.py
  SETUP.md                 # This file
  CLAUDE.md                # Agent guidance
  FEATURES.md              # Feature documentation
```

---

## Verification Checklist

Run through this after setup to confirm everything works.

### Tier 1: Core Dashboard

- [ ] API health: `curl http://localhost:8020/health` returns `{"status": "healthy", ...}`
- [ ] API has sessions: health response shows `session_count > 0`
- [ ] API projects endpoint: `curl http://localhost:8020/projects` returns JSON list
- [ ] Frontend loads: Browser at http://localhost:5180 shows home page
- [ ] Projects visible: Clicking "Projects" shows your Claude Code projects
- [ ] Project detail works: Clicking a project shows sessions with stats
- [ ] Session detail works: Clicking a session shows conversation
- [ ] Session timeline works: Session detail tab shows timeline
- [ ] Analytics available: `/analytics` page loads

### Tier 2: Live Monitoring

- [ ] Hook script exists: `ls ~/.claude/hooks/live_session_tracker.py`
- [ ] Hook registered: `grep "SessionStart" ~/.claude/settings.json`
- [ ] State directory exists: `ls ~/.claude_karma/live-sessions/`
- [ ] Live sessions appear: Start a new Claude Code session, then check dashboard home page
- [ ] Status badge works: Live sessions show status color (green = LIVE, blue = WAITING)
- [ ] Recently ended section: Sessions you just ended appear in "Recently Ended"

### Tier 3: Smart Titles

- [ ] Hook script exists: `ls ~/.claude/hooks/session_title_generator.py`
- [ ] Hook registered: `grep "session_title_generator" ~/.claude/settings.json`
- [ ] New sessions titled: End a new Claude Code session, check dashboard for descriptive title
- [ ] Backfill complete: `cd api && python3 scripts/backfill_titles.py` ran without errors
- [ ] Existing sessions titled: Old sessions now have titles instead of just slugs

### Tier 4: Auto-Link Tickets

- [ ] Skill installed: `ls ~/.claude/skills/link-ticket-to-session/SKILL.md`
- [ ] Skill triggers: `/link-ticket-to-session <ref>` in a session posts a link visible at `http://localhost:8020/sessions/<uuid>/tickets`
- [ ] Branch hook installed (optional): `ls ~/.claude/hooks/ticket_branch_detector.py`
- [ ] Branch hook registered (optional): `grep "ticket_branch_detector" ~/.claude/settings.json`
- [ ] Branch config exists (optional): `cat ~/.claude_karma/config.json | grep branch_detect_enabled`
- [ ] Branch auto-link works (optional): check out `feat/LINEAR-123-test`, start a new session, verify a link with `"link_source":"branch"` is created

---

## Troubleshooting

### API Won't Start

**Symptom:** `uvicorn main:app` fails or hangs

```bash
# Check Python version (API requires 3.10+)
python3 --version

# Verify requirements installed
cd api && pip install -r requirements.txt

# Check port 8020 is free
lsof -ti:8020
# If in use, kill with: lsof -ti:8020 | xargs kill -9

# Check for syntax errors
python3 -c "import main" 2>&1 | head -20
```

### Frontend Won't Start

**Symptom:** `npm run dev` fails or port 5180 in use

```bash
# Check Node version (must be 18+)
node --version

# Clear node_modules and reinstall
cd frontend && rm -rf node_modules package-lock.json && npm install

# Check port 5180 is free
lsof -ti:5180
```

### Empty Projects List

**Symptom:** Dashboard shows no projects or 0 sessions

```bash
# Verify Claude Code has been used
ls ~/.claude/projects/

# Check sessions exist in a project
ls ~/.claude/projects/-Users-*/
```

If `~/.claude/projects/` is empty, use Claude Code to create a test session first.

### CORS Errors in Browser

**Symptom:** Console shows "Access to XMLHttpRequest blocked by CORS"

The API allows `http://localhost:5180` by default. If frontend runs elsewhere:

```bash
CLAUDE_KARMA_CORS_ORIGINS='["http://localhost:5180","http://localhost:3000"]' \
  uvicorn main:app --reload --port 8020
```

To save settings from there too, add the origin to `CLAUDE_KARMA_RC_TRUSTED_ORIGINS`.

### Live Sessions Not Appearing

**Symptom:** Tier 2 hook installed but no live indicators on dashboard

```bash
# 1. Check hook is registered
grep -c "SessionStart" ~/.claude/settings.json

# 2. Start a Claude Code session and check state files
watch -n1 'ls -la ~/.claude_karma/live-sessions/'

# 3. Check API sees live sessions
curl http://localhost:8020/live-sessions 2>/dev/null | python3 -m json.tool

# 4. Test hook manually
echo '{"hook_event_name":"SessionStart","session_id":"test","cwd":"/tmp"}' \
  | python3 ~/.claude/hooks/live_session_tracker.py
```

### Session Titles Not Generating

**Symptom:** Tier 3 hook installed but sessions have no titles

```bash
# 1. Check hook script exists
ls ~/.claude/hooks/session_title_generator.py

# 2. Verify API is running (required for this hook)
curl http://localhost:8020/health

# 3. Check Claude CLI available (optional, for Haiku titles)
which claude

# 4. Run backfill for existing sessions
cd api && python3 scripts/backfill_titles.py

# 5. Check API logs for errors
tail -50 ~/.claude_karma/api.log 2>/dev/null || echo "No log file"
```

### SQLite Database Issues

**Symptom:** API shows `"sqlite": {"ready": false}` in health endpoint

```bash
# 1. Check database exists
ls -la ~/.claude_karma/metadata.db

# 2. Verify API can write to directory
touch ~/.claude_karma/test.txt && rm ~/.claude_karma/test.txt

# 3. Force reindex (API must be running)
curl -X POST http://localhost:8020/admin/reindex

# 3b. Rebuild full-text search index
curl -X POST http://localhost:8020/admin/rebuild-fts

# 3c. Reclaim disk space
curl -X POST http://localhost:8020/admin/vacuum

# 4. Nuclear option: delete and rebuild
rm ~/.claude_karma/metadata.db*
# Then restart API (auto-recreates database)
```

### Subagent Tracking Not Working

**Symptom:** SubagentStart/SubagentStop events registered but not tracking

```bash
# Requires Claude Code 2.1.19+
claude --version

# Verify both events registered
grep -c "SubagentStart" ~/.claude/settings.json
grep -c "SubagentStop" ~/.claude/settings.json
```

On older Claude Code versions, subagent tracking is unavailable but everything else works.

---

## Updating

```bash
git pull origin main
```

### After Updating

```bash
# Reinstall dependencies if they changed
cd api && pip install -r requirements.txt
cd frontend && npm install

# Reindex SQLite if schema changed (always safe — incremental + idempotent)
curl -X POST http://localhost:8020/admin/reindex
```

### Schema Migrations

Karma applies schema migrations automatically on first start after each
update. Migrations are incremental (only the steps you haven't run yet)
and idempotent (safe to re-run). The current schema is **v12** and adds:

| Version | Adds |
|--------:|------|
| **v12** | `projects.git_identity` column (canonical `owner/repo` lowercase) for cross-checkout ticket aggregation. Backfilled by the periodic indexer within ~5 min, or immediately via `POST /admin/reindex`. |
| **v11** | `tickets` + `session_tickets` tables for ticket linking. |
| v10 | Skill/command linkage refresh. |
| v9 | `invocation_source` columns + worktree session resolution. |
| v8 | `subagent_skills`, `subagent_commands` tables. |
| ≤ v7 | Earlier schema foundations. |

If you ran an out-of-branch prototype (e.g. the syncthing sync v4
branch) and have leftover `sync_*` tables or non-dash-prefixed project
rows you want to clean up:

```sql
-- One-shot cleanup of syncthing prototype leftovers
DROP TABLE IF EXISTS sync_subscriptions;
DROP TABLE IF EXISTS sync_removed_members;
DROP TABLE IF EXISTS sync_events;
DROP TABLE IF EXISTS sync_projects;
DROP TABLE IF EXISTS sync_members;
DROP TABLE IF EXISTS sync_teams;
DELETE FROM projects WHERE encoded_name NOT LIKE '-%';
```

---

## Getting Help

- **API errors:** Check `uvicorn` terminal output
- **Frontend errors:** Check browser console (F12)
- **Hook issues:** Enable debug logging: `CLAUDE_KARMA_LOG_LEVEL=DEBUG`
- **File paths:** Verify `~/.claude/` and `~/.claude_karma/` exist and are readable
