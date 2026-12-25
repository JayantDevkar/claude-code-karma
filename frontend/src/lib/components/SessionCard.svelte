<script lang="ts">
	import {
		MessageSquare,
		Users,
		Clock,
		Sparkles,
		GitBranch,
		Monitor,
		Laptop,
		Coins
	} from 'lucide-svelte';
	import ResumeSessionButton from './ResumeSessionButton.svelte';
	import EndedByBadge from './EndedByBadge.svelte';
	import type { SessionSummary, LiveSessionSummary } from '$lib/api-types';
	import { statusConfig } from '$lib/live-session-config';
	import {
		formatRelativeTime,
		formatDuration as formatDurationUtil,
		getModelDisplayName,
		getModelBadgeLabel,
		getModelColor,
		modelColorConfig,
		currentSessionName,
		getSessionDisplayName,
		sessionHasTitle,
		getSessionDisplayPrompt,
		formatCost,
		formatDate,
		formatTokens,
		promptTitle
	} from '$lib/utils';
	import { getSessionUrlIdentifier } from '$lib/utils/sessionIdentifier';

	interface Props {
		session: SessionSummary;
		projectEncodedName: string;
		showBranch?: boolean; // Hide branch when inside branch accordion
		compact?: boolean; // Compact mode for grid view
		liveSession?: LiveSessionSummary | null; // Live session data for real-time status
		highlighted?: boolean;
	}

	let {
		session,
		projectEncodedName,
		showBranch = true,
		compact = false,
		liveSession = null,
		highlighted = false
	}: Props = $props();

	// Determine status (default to completed if not specified)
	const status = $derived(session.status || (session.duration_seconds ? 'completed' : 'active'));

	const modelColor = $derived(getModelColor(session.models_used));

	// Local formatDuration that returns null instead of '--' for card display
	function formatDuration(seconds?: number) {
		if (!seconds) return null;
		const result = formatDurationUtil(seconds);
		return result === '--' ? null : result;
	}

	const hasBranch = $derived(
		showBranch && session.git_branches && session.git_branches.length > 0
	);

	// Live session status handling
	const hasLiveStatus = $derived(liveSession !== null);
	const liveStatusConfig = $derived(
		liveSession && liveSession.status in statusConfig ? statusConfig[liveSession.status] : null
	);

	// Check if this is a recently ended session (within 45 min) - should use model colors
	const isRecentlyEnded = $derived(liveSession?.status === 'ended');

	// Background color:
	// - Active live status (not ended) → status tint
	// - Recently ended (≤45 min) → default bg (model-based)
	// - Old sessions (no live data) → faint gray tint
	const cardBackground = $derived(
		hasLiveStatus
			? isRecentlyEnded
				? 'var(--bg-subtle)' // Recently ended → default
				: (liveStatusConfig?.bgTint ?? 'var(--bg-subtle)') // Active → status tint
			: 'var(--status-ended-bg)' // Old → faint gray
	);

	// Left border color:
	// - Active live status (not ended) → status color
	// - Recently ended (≤45 min) → model color
	// - Old sessions → faint gray
	const leftBorderColor = $derived(
		hasLiveStatus
			? isRecentlyEnded
				? modelColorConfig[modelColor].border // Recently ended → model
				: (liveStatusConfig?.color ?? modelColorConfig[modelColor].border) // Active → status
			: 'var(--text-faint)' // Old → faint
	);

	// Ring color for live sessions (used for subtle ring highlight)
	const ringColor = $derived(liveStatusConfig?.color ?? 'var(--success)');

	// Use live stats when available, fallback to session data
	const displayDuration = $derived(liveSession?.duration_seconds ?? session.duration_seconds);
	const displayMessageCount = $derived(liveSession?.message_count ?? session.message_count);
	const displaySubagentCount = $derived(liveSession?.subagent_count ?? session.subagent_count);
	const costTitle = $derived(
		`${formatTokens(session.tokens_with_subagents)} tokens · ${formatCost(session.cost_with_subagents)}\nInput + output + cache reads/writes, incl. subagents`
	);
	const displaySlug = $derived(liveSession?.slug ?? session.slug);

	// Session title display (shared logic from utils)
	const sessionName = $derived(currentSessionName(session, liveSession));
	const hasTitle = $derived(
		sessionHasTitle(session.session_titles, session.chain_title, sessionName)
	);
	const displayName = $derived(
		getSessionDisplayName(
			session.session_titles,
			displaySlug,
			session.uuid,
			session.chain_title,
			sessionName
		)
	);
	const displayPrompt = $derived(
		getSessionDisplayPrompt(session.initial_prompt, session.session_titles)
	);
	// An untitled session reads as its prompt's first line, not a hex id, and the prompt is not repeated below
	const promptName = $derived(hasTitle ? '' : promptTitle(session.initial_prompt));
	const shownName = $derived(promptName || displayName);
	const named = $derived(hasTitle || !!promptName);
	// One date format on every card; the relative time is on hover
	const startedLabel = $derived(formatDate(session.start_time));
	const startedAgo = $derived(formatRelativeTime(session.start_time));

	// Determine URL identifier:
	// - If session is part of a chain (chain_info exists), use UUID to disambiguate
	// - Otherwise, use slug for human-readable URLs, or UUID prefix as fallback
	// Shared with last-opened-highlight comparisons via sessionIdentifier helper.
	const urlIdentifier = $derived(getSessionUrlIdentifier(session, liveSession));

	// Build live status text for accessibility
	const liveStatusText = $derived(
		hasLiveStatus && liveSession?.status ? `, status: ${liveSession.status}` : ''
	);

	// Resume chip: show whenever the session isn't actively running. Historical
	// sessions usually have no liveSession record, so the absence of liveSession
	// implies "concluded" (any UUID can be resumed via `claude --resume`).
	const showResumeChip = $derived(
		!liveSession || !['active', 'idle', 'starting'].includes(liveSession.status)
	);
</script>

<a
	href="/projects/{projectEncodedName}/{urlIdentifier}"
	aria-label="Session {displayName}, {displayMessageCount} messages{liveStatusText}"
	class="
		flex flex-col h-full
		border border-l-[3px] border-[var(--border)]
		rounded-[var(--radius-md)]
		no-underline
		transition-all
		hover:shadow-md
		group
		focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)] focus-visible:ring-offset-2 focus-visible:ring-offset-[var(--bg-base)]
		{hasLiveStatus && !isRecentlyEnded ? 'ring-1 ring-opacity-50' : ''}
		{highlighted ? 'session-highlight' : ''}
		overflow-hidden
	"
	style="
		background-color: {cardBackground};
		border-left-color: {leftBorderColor};
		{hasLiveStatus && !isRecentlyEnded ? `--tw-ring-color: ${ringColor};` : ''}
		transition-duration: var(--duration-fast);
		transition-timing-function: var(--ease);
	"
	data-list-item
>
	{#if compact}
		<!-- COMPACT MODE: Minimal layout for dense grid -->
		<div class="p-3 pl-4">
			<div class="flex items-center gap-2 mb-1.5">
				<!-- Model Icon (smaller) -->
				<div
					class="flex h-6 w-6 items-center justify-center rounded shrink-0"
					style="background-color: {modelColorConfig[modelColor].iconBg};"
				>
					<Sparkles
						size={12}
						strokeWidth={2}
						class={modelColorConfig[modelColor].sparkle}
					/>
				</div>

				<!-- Session Name (name → title → slug → uuid) -->
				<span
					class="text-xs font-medium truncate flex-1"
					class:text-[var(--accent)]={named}
					class:text-[var(--text-secondary)]={!named}
					class:italic={!named}
					class:font-mono={!named && !displaySlug}
					title={shownName}
				>
					{shownName}
				</span>

				<!-- Time: show "ended X ago" for recently ended, otherwise start time -->
				<span class="text-[10px] text-[var(--text-muted)] tabular-nums shrink-0" title={startedAgo}>
					{#if isRecentlyEnded && liveSession?.updated_at}
						ended {formatRelativeTime(liveSession.updated_at)}
					{:else}
						{startedLabel}
					{/if}
				</span>
			</div>

			<!-- Branch + Key Stats -->
			<div class="flex items-center gap-2 text-[10px] text-[var(--text-muted)]">
				{#if hasBranch}
					<div class="flex items-center gap-1 truncate">
						<GitBranch size={10} strokeWidth={2} class="text-[var(--nav-teal)]" />
						<span class="truncate" title={session.git_branches[0]}
							>{session.git_branches[0]}</span
						>
					</div>
					<span class="text-[var(--text-faint)]">·</span>
				{/if}
				<div class="flex items-center gap-1">
					<MessageSquare size={10} strokeWidth={2} class="text-[var(--nav-blue)]" />
					<span class="tabular-nums">{displayMessageCount}</span>
				</div>
				{#if session.cost_with_subagents}
					<div class="flex items-center gap-1" title={costTitle}>
						<Coins size={10} strokeWidth={2} class="text-[var(--nav-green)]" />
						<span class="tabular-nums">{formatCost(session.cost_with_subagents)}</span>
					</div>
				{/if}
				{#if displaySubagentCount > 0}
					<div class="flex items-center gap-1">
						<Users size={10} strokeWidth={2} class="text-[var(--nav-purple)]" />
						<span class="tabular-nums">{displaySubagentCount}</span>
					</div>
				{/if}
			</div>

			{#if displayPrompt && !promptName}
				<p class="text-[10px] text-[var(--text-muted)] truncate mt-1" title={displayPrompt}>
					{displayPrompt}
				</p>
			{/if}
			{#if session.ended_by || session.session_source === 'desktop' || session.machine}
				<div class="flex flex-wrap items-center gap-2 mt-1 text-[10px] text-[var(--text-muted)] min-w-0">
					<EndedByBadge endedBy={session.ended_by} resetsAt={session.ended_resets_at} />
					{#if session.session_source === 'desktop'}
						<div class="flex items-center gap-0.5" title="Claude Desktop session">
							<Monitor size={10} strokeWidth={2} />
							<span>Desktop</span>
						</div>
					{/if}
					{#if session.machine}
						<div class="flex items-center gap-0.5 min-w-0" title="Synced from {session.machine}">
							<Laptop size={10} strokeWidth={2} class="shrink-0" />
							<span class="truncate">{session.machine}</span>
						</div>
					{/if}
				</div>
			{/if}
		</div>
	{:else}
		<!-- FULL MODE: Original detailed layout -->
		<!-- HEADER ZONE: Primary identification -->
		<div class="p-4 pb-3 pl-5">
			<!-- Top Row: Icon + Name + Time -->
			<div class="flex items-start gap-3">
				<!-- Model Icon with colored background -->
				<div
					class="flex h-8 w-8 items-center justify-center rounded-lg shrink-0 transition-colors"
					style="background-color: {modelColorConfig[modelColor].iconBg};"
				>
					<Sparkles
						size={16}
						strokeWidth={2}
						class={modelColorConfig[modelColor].sparkle}
					/>
				</div>

				<div class="flex-1 min-w-0">
					<div class="flex items-start justify-between gap-2 mb-0.5">
						<!-- Session name on up to two lines: name, title, the prompt's first line, else slug or id -->
						<div class="flex items-center gap-2 min-w-0">
							<span
								class="text-sm font-medium line-clamp-2 [overflow-wrap:anywhere]"
								class:text-[var(--accent)]={named}
								class:text-[var(--text-secondary)]={!named}
								class:italic={!named}
								class:font-mono={!named && !displaySlug}
								title={shownName}
							>
								{shownName}
							</span>
						</div>

						<!-- Timestamp: show "ended X ago" for recently ended, otherwise "started X ago" -->
						<span class="text-xs text-[var(--text-muted)] tabular-nums shrink-0" title={startedAgo}>
							{#if isRecentlyEnded && liveSession?.updated_at}
								ended {formatRelativeTime(liveSession.updated_at)}
							{:else}
								{startedLabel}
							{/if}
						</span>
					</div>

					<!-- Branch Badge (when showBranch is true) -->
					{#if hasBranch}
						<div class="flex items-center gap-1.5">
							<GitBranch size={12} strokeWidth={2} class="text-[var(--nav-teal)]" />
							<span class="text-xs font-medium text-[var(--text-secondary)] truncate">
								{session.git_branches[0]}
							</span>
						</div>
					{/if}
				</div>
			</div>
		</div>

		<!-- BODY ZONE: Context/prompt -->
		<div class="px-4 pb-4 pl-5 flex-grow">
			{#if displayPrompt && !promptName}
				<p
					class="text-sm text-[var(--text-secondary)] leading-relaxed line-clamp-2 bg-[var(--bg-muted)] px-2 py-1.5 rounded-md"
				>
					{displayPrompt}
				</p>
			{:else if !displayPrompt}
				<p class="text-sm text-[var(--text-muted)] italic">No prompt recorded</p>
			{/if}
		</div>

		<!-- FOOTER ZONE: Stats row -->
		<div
			class="px-4 py-2.5 pl-5 border-t border-[var(--border)] flex flex-wrap items-center justify-between gap-x-2 gap-y-2 text-xs text-[var(--text-muted)]"
		>
			<!-- Stats Group: flex-1 squeezes the stats before the badges drop to their own row -->
			<div class="flex flex-1 items-center gap-3">
				<!-- Messages -->
				<div class="flex items-center gap-1" title="{displayMessageCount} messages">
					<MessageSquare size={13} strokeWidth={2} class="text-[var(--nav-blue)]" />
					<span class="tabular-nums font-medium">{displayMessageCount}</span>
				</div>

				<!-- Duration (live-updated for active sessions) -->
				{#if formatDuration(displayDuration)}
					<div
						class="flex items-center gap-1 whitespace-nowrap"
						title="Duration: {formatDuration(displayDuration)}"
					>
						<Clock size={13} strokeWidth={2} class="text-[var(--nav-orange)]" />
						<span class="tabular-nums font-medium"
							>{formatDuration(displayDuration)}</span
						>
					</div>
				{/if}

				<!-- Subagents -->
				{#if displaySubagentCount > 0}
					<div class="flex items-center gap-1" title="{displaySubagentCount} agents">
						<Users size={13} strokeWidth={2} class="text-[var(--nav-purple)]" />
						<span class="tabular-nums font-medium">{displaySubagentCount}</span>
					</div>
				{/if}

				<!-- Cost incl. subagents; tokens on hover -->
				{#if session.cost_with_subagents}
					<div class="flex items-center gap-1" title={costTitle}>
						<Coins size={13} strokeWidth={2} class="text-[var(--nav-green)]" />
						<span class="tabular-nums font-medium"
							>{formatCost(session.cost_with_subagents)}</span
						>
					</div>
				{/if}
			</div>

			<!-- Badges -->
			<div class="flex flex-wrap items-center justify-end gap-1.5 min-w-0 ml-auto">
				<!-- Resume chip: only for ended sessions -->
				{#if showResumeChip}
					<ResumeSessionButton sessionUuid={session.uuid} machine={session.machine} />
				{/if}
				<EndedByBadge endedBy={session.ended_by} resetsAt={session.ended_resets_at} />
				{#if session.session_source === 'desktop'}
					<div
						class="flex items-center gap-1 px-2 py-0.5 rounded-full border bg-[var(--bg-muted)] text-[var(--text-secondary)] border-[var(--border)]"
						title="Claude Desktop session"
					>
						<Monitor size={10} strokeWidth={2} />
						<span class="font-medium text-[11px]">Desktop</span>
					</div>
				{/if}
				{#if session.machine}
					<div
						class="flex items-center gap-1 px-2 py-0.5 rounded-full border bg-[var(--bg-muted)] text-[var(--text-secondary)] border-[var(--border)]"
						title="Synced from {session.machine}"
					>
						<Laptop size={10} strokeWidth={2} />
						<span class="font-medium text-[11px] max-w-[10rem] truncate">{session.machine}</span>
					</div>
				{/if}
				<!-- Model Badge -->
				{#if session.models_used?.length}
				<div
					class="flex items-center gap-1 px-2 py-0.5 rounded-full border {modelColorConfig[
						modelColor
					].badge}"
				>
					<Sparkles
						size={10}
						strokeWidth={2}
						class={modelColorConfig[modelColor].sparkle}
					/>
					<span class="font-medium text-[var(--text-secondary)] text-[11px]"
						>{getModelBadgeLabel(session.models_used[0] || '')}</span
					>
				</div>
				{/if}
			</div>
		</div>
	{/if}
</a>
