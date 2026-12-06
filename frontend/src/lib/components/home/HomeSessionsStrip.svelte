<script lang="ts">
	import { onMount, onDestroy } from 'svelte';
	import type { LiveSessionSummary } from '$lib/api-types';
	import { projectHrefFromSession } from '$lib/utils/project-url';
	import { getProjectDisplayName as projectName } from '$lib/utils/live-session-display';
	import { getSessionDisplayLabel } from '$lib/utils/sessionIdentifier';
	import { statusConfig, liveStatusTitle } from '$lib/live-session-config';
	import TerminalFocusButton from '$lib/components/TerminalFocusButton.svelte';
	import { API_BASE } from '$lib/config';

	// How many recent sessions to surface in the strip.
	const MAX_ROWS = 3;
	// Poll cadence for the glanceable home strip (lighter than the full
	// real-time terminal which polls every ~1s).
	const POLL_MS = 10_000;

	let sessions = $state<LiveSessionSummary[]>([]);
	let loading = $state(true);
	let error = $state<string | null>(null);

	let pollInterval: ReturnType<typeof setInterval> | null = null;
	let isFetching = false;
	let abortController: AbortController | null = null;
	let lastFetchTime = 0;

	// Most recent sessions first, capped to MAX_ROWS.
	const recent = $derived(
		[...sessions]
			.sort((a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime())
			.slice(0, MAX_ROWS)
	);

	const counts = $derived({
		active: sessions.filter(
			(s) => s.status === 'active' || s.status === 'waiting' || s.status === 'starting'
		).length,
		stale: sessions.filter((s) => s.status === 'stale').length
	});

	async function fetchSessions() {
		if (isFetching) return;
		isFetching = true;

		const fetchTime = Date.now();
		lastFetchTime = fetchTime;
		abortController = new AbortController();

		try {
			const res = await fetch(`${API_BASE}/live-sessions/active`, {
				signal: abortController.signal
			});
			if (fetchTime !== lastFetchTime) return;

			if (res.ok) {
				sessions = await res.json();
				error = null;
			} else {
				error = 'Failed to fetch';
			}
		} catch (e) {
			if (e instanceof Error && e.name === 'AbortError') return;
			if (fetchTime !== lastFetchTime) return;
			error = 'Cannot connect to API';
		} finally {
			if (fetchTime === lastFetchTime) {
				isFetching = false;
				loading = false;
			}
		}
	}

	function formatDuration(seconds: number): string {
		const mins = Math.floor(seconds / 60);
		const hrs = Math.floor(mins / 60);
		if (hrs > 0) return `${hrs}h ${mins % 60}m`;
		if (mins > 0) return `${mins}m`;
		return `${Math.floor(seconds)}s`;
	}

	function sessionUrl(session: LiveSessionSummary): string {
		if (!session.project_encoded_name) return '#';
		const identifier = getSessionDisplayLabel(session.session_id, session.slug);
		return projectHrefFromSession(session, `/${identifier}`);
	}

	function canNavigate(session: LiveSessionSummary): boolean {
		return !!session.project_encoded_name;
	}

	onMount(() => {
		fetchSessions();
		pollInterval = setInterval(fetchSessions, POLL_MS);
	});

	onDestroy(() => {
		if (pollInterval) clearInterval(pollInterval);
		if (abortController) abortController.abort();
	});
</script>

<!-- Hide the strip entirely once loaded with no sessions and no error (pure launcher). -->
{#if loading || error || sessions.length > 0}
	<div class="strip">
		<div class="strip-header">
			<span class="cmd">$ live-sessions</span>
			<div class="meta">
				<span class="legend">
					<span class="legend-item"
						><span class="dot" style="background: var(--success)"></span>active</span
					>
					<span class="legend-item"
						><span class="dot" style="background: var(--status-idle)"></span>idle</span
					>
					<span class="legend-item"
						><span class="dot" style="background: var(--error)"></span>stale</span
					>
					{#if sessions.some((s) => s.status === 'interrupted')}
						<span class="legend-item"
							><span class="dot" style="background: {statusConfig.interrupted.color}"
							></span>interrupted</span
						>
					{/if}
				</span>
				<span class="count">
					{#if loading}
						[…]
					{:else if error}
						[error]
					{:else}
						[{counts.active} active, {counts.stale} stale]
					{/if}
				</span>
				<a href="/sessions" class="view-all">view all →</a>
			</div>
		</div>

		<div class="rows">
			{#if loading}
				<div class="muted-row">Loading…</div>
			{:else if error}
				<div class="muted-row">{error} — is the API running on port 8020?</div>
			{:else}
				{#each recent as session (session.session_id)}
					{@const config = statusConfig[session.status]}
					{@const canLink = canNavigate(session)}
					<!-- Stretched link keeps the row navigable without nesting the button in an <a>. -->
					<div class="row" class:clickable={canLink}>
						{#if canLink}
							<a
								class="row-link"
								href={sessionUrl(session)}
								aria-label={`Open session ${getSessionDisplayLabel(session.session_id, session.slug)}`}
							></a>
						{/if}
						<span class="left">
							<span
								class="dot"
								title={liveStatusTitle(session)}
								class:pulse={config.pulse}
								style="background: {config.color}"
							></span>
							<span class="id"
								>{getSessionDisplayLabel(session.session_id, session.slug)}</span
							>
							<span class="project" title={session.cwd}>{projectName(session)}</span>
						</span>
						<span class="right">
							<span class="time">{formatDuration(session.duration_seconds)}</span>
							{#if session.status !== 'ended' && session.can_focus_terminal}
								<TerminalFocusButton sessionId={session.session_id} />
							{/if}
						</span>
					</div>
				{/each}
			{/if}
		</div>
	</div>
{/if}

<style>
	.strip {
		background: var(--bg-subtle);
		border: 1px solid var(--border);
		border-radius: var(--radius-md, 8px);
		overflow: hidden;
	}

	.strip-header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 9px 14px;
		border-bottom: 1px solid var(--border-subtle);
	}

	.cmd {
		font-family: var(--font-mono);
		font-size: 11.5px;
		font-weight: 500;
		color: var(--nav-teal, #0891b2);
	}

	.meta {
		display: flex;
		flex-wrap: wrap;
		justify-content: flex-end;
		align-items: center;
		gap: 2px 10px;
		min-width: 0;
	}

	.count {
		font-family: var(--font-mono);
		font-size: 10.5px;
		color: var(--text-faint);
	}

	.view-all {
		font-size: 11px;
		font-weight: 500;
		color: var(--accent);
		text-decoration: none;
	}

	.view-all:hover {
		text-decoration: underline;
	}

	.rows {
		display: flex;
		flex-direction: column;
		gap: 7px;
		padding: 8px 14px;
	}

	.muted-row {
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-faint);
	}

	.row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
		text-decoration: none;
		color: inherit;
		border-radius: var(--radius-sm, 4px);
		padding: 1px 0;
		position: relative;
	}

	.row-link {
		position: absolute;
		inset: 0;
		border-radius: inherit;
	}

	.row.clickable:hover {
		background: var(--bg-muted);
	}

	.left {
		display: flex;
		align-items: center;
		gap: 8px;
		min-width: 0;
	}

	.legend {
		display: flex;
		flex-wrap: wrap;
		justify-content: flex-end;
		align-items: center;
		gap: 2px 10px;
	}

	.legend-item {
		display: flex;
		align-items: center;
		gap: 4px;
		font-family: var(--font-mono);
		font-size: 9.5px;
		color: var(--text-faint);
	}

	.dot {
		width: 6px;
		height: 6px;
		border-radius: 50%;
		flex-shrink: 0;
	}

	.pulse {
		animation: pulse 2s ease infinite;
	}

	@keyframes pulse {
		0%,
		100% {
			opacity: 1;
		}
		50% {
			opacity: 0.4;
		}
	}

	.id {
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--accent);
		white-space: nowrap;
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
	}

	.project {
		font-family: var(--font-mono);
		font-size: 10px;
		color: var(--text-muted);
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.right {
		display: flex;
		align-items: center;
		gap: 6px;
		flex-shrink: 0;
	}

	.time {
		font-family: var(--font-mono);
		font-size: 10px;
		color: var(--text-faint);
		flex-shrink: 0;
		font-variant-numeric: tabular-nums;
	}
</style>
