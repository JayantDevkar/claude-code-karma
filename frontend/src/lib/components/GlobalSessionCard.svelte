<script lang="ts">
	import { goto } from '$app/navigation';
	import {
		MessageSquare,
		Users,
		Clock,
		Sparkles,
		GitBranch,
		Folder,
		Monitor,
		Bot,
		Laptop,
		Coins
	} from 'lucide-svelte';
	import type { SessionWithContext, LiveSessionSummary } from '$lib/api-types';
	import EndedByBadge from './EndedByBadge.svelte';
	import { projectHrefFromSession } from '$lib/utils/project-url';
	import { getSessionDisplayLabel } from '$lib/utils/sessionIdentifier';
	import { statusConfig } from '$lib/live-session-config';
	import {
		formatRelativeTime,
		formatDuration as formatDurationUtil,
		getModelDisplayName,
		getModelBadgeLabel,
		getModelColor,
		modelColorConfig,
		getProjectNameFromEncoded,
		currentSessionName,
		getSessionDisplayName,
		sessionHasTitle,
		getSessionDisplayPrompt,
		formatCost,
		formatDate,
		formatTokens,
		promptTitle
	} from '$lib/utils';

	interface Props {
		session: SessionWithContext;
		compact?: boolean;
		liveSession?: LiveSessionSummary | null;
		toolSource?: 'main' | 'subagent' | 'both';
		subagentHref?: string;
		highlighted?: boolean;
	}

	let {
		session,
		compact = false,
		liveSession = null,
		toolSource,
		subagentHref,
		highlighted = false
	}: Props = $props();

	const showSubagentBadge = $derived(toolSource === 'subagent' || toolSource === 'both');
	const subagentLabel = $derived(toolSource === 'both' ? 'main + subagent' : 'via subagent');

	const modelColor = $derived(getModelColor(session.models_used));
	const hasBranch = $derived(session.git_branches && session.git_branches.length > 0);

	// Parse project name from encoded name to preserve hyphens (e.g., "claude-karma" not "karma")
	const displayProjectName = $derived(
		session.project_display_name ||
			session.project_name ||
			getProjectNameFromEncoded(session.project_encoded_name ?? '')
	);

	// Local formatDuration that returns null instead of '--' for card display
	function formatDuration(seconds?: number) {
		if (!seconds) return null;
		const result = formatDurationUtil(seconds);
		return result === '--' ? null : result;
	}

	// Live session status handling
	const hasLiveStatus = $derived(liveSession !== null);
	const liveStatusConfig = $derived(
		liveSession && liveSession.status in statusConfig ? statusConfig[liveSession.status] : null
	);

	// Check if this is a recently ended session (within 45 min) - should use model colors
	const isRecentlyEnded = $derived(liveSession?.status === 'ended');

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
	const urlIdentifier = $derived(getSessionDisplayLabel(session.uuid, session.slug, displaySlug));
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
	const durationDisplay = $derived(formatDuration(displayDuration));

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

	// Build live status text for accessibility
	const liveStatusText = $derived(
		hasLiveStatus && liveSession?.status ? `, status: ${liveSession.status}` : ''
	);
</script>

<a
	href={projectHrefFromSession(session, `/${urlIdentifier}`)}
	aria-label="Session {displayName}, {displayProjectName}, {displayMessageCount} messages{liveStatusText}"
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

			<!-- Project + Key Stats -->
			<div class="flex items-center gap-2 text-[10px] text-[var(--text-muted)]">
				<div class="flex items-center gap-1 truncate">
					<Folder size={10} strokeWidth={2} />
					<span class="truncate" title={displayProjectName}>{displayProjectName}</span>
				</div>
				<span class="text-[var(--text-faint)]">·</span>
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
			{#if session.ended_by || session.session_source === 'desktop' || session.machine || showSubagentBadge}
				<div class="flex flex-wrap items-center gap-2 mt-1 text-[10px] text-[var(--text-muted)] min-w-0">
					<EndedByBadge endedBy={session.ended_by} resetsAt={session.ended_resets_at} />
					{#if session.session_source === 'desktop'}
						<div class="flex items-center gap-0.5" title="Claude Desktop session">
							<Monitor size={10} strokeWidth={2} />
							<span>Desktop</span>
						</div>
					{/if}
					{#if session.machine}
						<div
							class="flex items-center gap-0.5 min-w-0"
							title={`Synced from ${session.machine}`}
						>
							<Laptop size={10} strokeWidth={2} class="shrink-0" />
							<span class="truncate">{session.machine}</span>
						</div>
					{/if}
					{#if showSubagentBadge}
						<div class="flex items-center gap-0.5">
							<Bot size={10} strokeWidth={2} />
							<span>{toolSource === 'both' ? 'both' : 'subagent'}</span>
						</div>
					{/if}
				</div>
			{/if}
		</div>
	{:else}
		<!-- FULL MODE: Original detailed layout -->
		<!-- HEADER ZONE: Primary identification -->
		<div class="p-4 pb-3 pl-5">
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
						<!-- Time: show "ended X ago" for recently ended, otherwise start time -->
						<span class="text-xs text-[var(--text-muted)] tabular-nums shrink-0" title={startedAgo}>
							{#if isRecentlyEnded && liveSession?.updated_at}
								ended {formatRelativeTime(liveSession.updated_at)}
							{:else}
								{startedLabel}
							{/if}
						</span>
					</div>

					<!-- Project Badge -->
					<div class="flex items-center gap-1.5">
						<Folder size={12} strokeWidth={2} class="text-[var(--text-muted)]" />
						<span class="text-xs font-medium text-[var(--text-secondary)] truncate">
							{displayProjectName}
						</span>
					</div>

					<!-- Branch Badge (when available) -->
					{#if hasBranch}
						<div class="flex items-center gap-1.5 mt-0.5">
							<GitBranch size={12} strokeWidth={2} class="text-[var(--nav-teal)]" />
							<span
								class="text-xs text-[var(--text-muted)] truncate max-w-[200px]"
								title={session.git_branches[0]}
							>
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

		<!-- FOOTER ZONE: Clean stats row -->
		<div
			class="px-4 py-2.5 pl-5 border-t border-[var(--border)] flex flex-wrap items-center justify-between gap-x-2 gap-y-2 text-xs text-[var(--text-muted)]"
		>
			<!-- Stats Group: flex-1 squeezes the stats before the badges drop to their own row -->
			<div class="flex flex-1 items-center gap-3">
				<div class="flex items-center gap-1" title="{displayMessageCount} messages">
					<MessageSquare size={13} strokeWidth={2} class="text-[var(--nav-blue)]" />
					<span class="tabular-nums font-medium">{displayMessageCount}</span>
				</div>

				{#if durationDisplay}
					<div class="flex items-center gap-1 whitespace-nowrap" title="Duration: {durationDisplay}">
						<Clock size={13} strokeWidth={2} class="text-[var(--nav-orange)]" />
						<span class="tabular-nums font-medium">{durationDisplay}</span>
					</div>
				{/if}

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
				<EndedByBadge endedBy={session.ended_by} resetsAt={session.ended_resets_at} />
				{#if showSubagentBadge}
					{#if subagentHref}
						<button
							type="button"
							onclick={(e) => {
								e.preventDefault();
								e.stopPropagation();
								goto(subagentHref);
							}}
							class="flex items-center gap-1 px-2 py-0.5 rounded-full border bg-[var(--bg-muted)] text-[var(--text-secondary)] border-[var(--border)] hover:bg-[var(--accent)] hover:text-white hover:border-[var(--accent)] transition-colors cursor-pointer"
							title="View subagent"
						>
							<Bot size={10} strokeWidth={2} />
							<span class="font-medium text-[11px]">{subagentLabel}</span>
						</button>
					{:else}
						<div
							class="flex items-center gap-1 px-2 py-0.5 rounded-full border bg-[var(--bg-muted)] text-[var(--text-secondary)] border-[var(--border)]"
						>
							<Bot size={10} strokeWidth={2} />
							<span class="font-medium text-[11px]">{subagentLabel}</span>
						</div>
					{/if}
				{/if}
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
						title={`Synced from ${session.machine}`}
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
					<span class="font-medium text-[var(--text-secondary)] text-[11px]">
						{getModelBadgeLabel(session.models_used[0] || '')}
					</span>
				</div>
				{/if}
			</div>
		</div>
	{/if}
</a>
