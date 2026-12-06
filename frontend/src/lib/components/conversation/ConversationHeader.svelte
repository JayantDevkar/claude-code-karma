<script lang="ts">
	import { stopErrorReason } from '$lib/live-session-config';
	import {
		Calendar,
		Clock,
		ArrowLeft,
		Bot,
		Search,
		FileText,
		Terminal,
		Zap,
		RefreshCw,
		Minimize2,
		MessageCircle,
		Monitor,
		Copy,
		Laptop,
		Hash,
		GitBranch,
		Sparkles,
		Hourglass,
		Ban,
		CloudOff
	} from 'lucide-svelte';
	import { fade } from 'svelte/transition';
	import PageHeader from '$lib/components/layout/PageHeader.svelte';
	import TerminalFocusButton from '$lib/components/TerminalFocusButton.svelte';
	import ResumeSessionButton from '$lib/components/ResumeSessionButton.svelte';
	import { endingBanner } from '$lib/utils/endedBy';
	import { getNow } from '$lib/stores/clock.svelte';
	import RemoteControlToggle from '$lib/components/RemoteControlToggle.svelte';
	import type {
		ConversationEntity,
		LiveSessionSummary,
		LiveSessionStatus,
		SubagentStatus
	} from '$lib/api-types';
	import { isSubagentSession, isMainSession } from '$lib/api-types';
	import {
		activeTimeWasCapped,
		formatDuration,
		formatTimeRange,
		formatWallClock,
		getModelDisplayName,
		formatTokens,
		getProjectName,
		getSubagentTypeDisplayName,
		getEffectiveSubagentType,
		getSessionDisplayName,
		copyToClipboard
	} from '$lib/utils';
	import { displaySlug } from '$lib/utils/sessionIdentifier';
	import {
		getAgentColorVars,
		getAgentFullName,
		getAgentLabel,
		getModelTag,
		getTeamTag
	} from '$lib/utils/agent-identity';

	interface Props {
		entity: ConversationEntity;
		encodedName: string;
		sessionSlug: string;
		projectPath?: string;
		parentSessionSlug?: string;
		liveStatus?: LiveSessionSummary | null;
		isRefreshing?: boolean;
		/** Opens the conversation at this time: the banner's "Show where" */
		onJumpTo?: (at: string) => void;
	}

	let {
		entity,
		encodedName,
		sessionSlug,
		projectPath,
		parentSessionSlug,
		liveStatus,
		isRefreshing = false,
		onJumpTo
	}: Props = $props();

	let ending = $derived(
		endingBanner(
			entity.ended_by,
			entity.ended_resets_at,
			entity.ended_at,
			entity.ended_message,
			getNow()
		)
	);

	// Debounced refresh indicator - ensures minimum visibility duration
	const MIN_DISPLAY_MS = 600;
	let showRefreshIndicator = $state(false);
	let hideTimeout: ReturnType<typeof setTimeout> | null = null;
	let showStartTime: number | null = null;

	$effect(() => {
		if (isRefreshing) {
			// Clear any pending hide
			if (hideTimeout) {
				clearTimeout(hideTimeout);
				hideTimeout = null;
			}
			showRefreshIndicator = true;
			showStartTime = Date.now();
		} else if (showRefreshIndicator) {
			// Calculate remaining time to meet minimum display
			const elapsed = showStartTime ? Date.now() - showStartTime : 0;
			const remaining = Math.max(0, MIN_DISPLAY_MS - elapsed);

			hideTimeout = setTimeout(() => {
				showRefreshIndicator = false;
				showStartTime = null;
			}, remaining);
		}

		return () => {
			if (hideTimeout) {
				clearTimeout(hideTimeout);
			}
		};
	});

	// Status configuration for live sessions
	const statusConfig: Record<
		LiveSessionStatus,
		{ color: string; textColor?: string; label: string; pulse: boolean }
	> = {
		starting: { color: 'var(--nav-purple)', label: 'starting', pulse: true },
		active: { color: 'var(--success)', label: 'active', pulse: true },
		idle: {
			color: 'var(--status-idle)',
			textColor: 'var(--status-idle-text)',
			label: 'idle',
			pulse: false
		},
		waiting: { color: 'var(--info)', label: 'waiting', pulse: false },
		stopped: { color: 'var(--text-muted)', label: 'stopped', pulse: false },
		stale: { color: 'var(--error)', label: 'stale', pulse: false },
		interrupted: {
			color: 'var(--nav-orange)',
			textColor: 'var(--status-interrupted-text)',
			label: 'interrupted',
			pulse: false
		},
		ended: { color: 'var(--text-faint)', label: 'ended', pulse: false }
	};

	// Status configuration for subagents (independent from parent session)
	const subagentStatusConfig: Record<
		SubagentStatus,
		{ color: string; textColor?: string; label: string; pulse: boolean }
	> = {
		running: { color: 'var(--success)', label: 'running', pulse: true },
		completed: { color: 'var(--info)', label: 'completed', pulse: false },
		error: { color: 'var(--error)', label: 'error', pulse: false },
		interrupted: { color: 'var(--text-muted)', label: 'interrupted', pulse: false }
	};

	// Derive subagent's own status from parent session's liveStatus.subagents
	let subagentLiveStatus = $derived.by(() => {
		if (!isSubagentSession(entity) || !liveStatus) return null;
		const agentId = entity.agent_id;
		// Look up this subagent's status in the parent's subagents dict
		const agentState = liveStatus.subagents?.[agentId];
		return agentState || null;
	});

	// Enhanced subagent status: derive active/idle from running state + entity timestamps
	let enhancedSubagentStatus = $derived.by(() => {
		if (!subagentLiveStatus) return null;

		// If not running, use the raw status as-is
		if (subagentLiveStatus.status !== 'running') {
			return subagentLiveStatus.status as string;
		}

		// For running agents, derive active vs idle from entity end_time
		if (isSubagentSession(entity) && entity.end_time) {
			const lastActivity = new Date(entity.end_time).getTime();
			const now = Date.now();
			const idleMs = now - lastActivity;
			// 15 second threshold for idle detection
			if (idleMs > 15000) {
				return 'idle';
			}
		}
		return 'active';
	});

	// Derive values based on entity type
	// Title: the session's title, else its prompt's first line, else its slug or id
	// For subagents, clean the agent ID for display (removes system prefixes)
	let title = $derived.by(() => {
		if (isSubagentSession(entity)) {
			return getAgentFullName(entity);
		}
		return getSessionDisplayName(
			entity.session_titles,
			entity.slug ?? undefined,
			entity.uuid,
			entity.chain_title,
			entity.initial_prompt
		);
	});

	// An unnamed agent is titled by its type, so the type badge and subtitle would only repeat it.
	let titleIsType = $derived(
		isSubagentSession(entity) && getAgentLabel(entity).secondary !== null
	);

	// Effective subagent type - use API value or infer from agent_id for system agents
	let effectiveSubagentType = $derived.by(() => {
		if (!isSubagentSession(entity)) return null;
		return getEffectiveSubagentType(entity.subagent_type, entity.agent_id);
	});

	let subtitle = $derived.by(() => {
		if (isSubagentSession(entity)) {
			// What the agent was asked to do, when known; the type is not repeated under a title that is the type.
			if (entity.description) return entity.description;
			return titleIsType ? '' : getSubagentTypeDisplayName(effectiveSubagentType);
		}
		// The id is in the breadcrumb and the copy button already
		return '';
	});

	// Team and model tags, worded like the subagent card and the timeline spawn card.
	let agentTags = $derived.by<string[]>(() => {
		if (!isSubagentSession(entity)) return [];
		return [getTeamTag(entity.team_name), getModelTag(entity.model)].filter(
			(tag): tag is string => !!tag
		);
	});

	let breadcrumbs = $derived.by(() => {
		const base = [
			{ label: 'Dashboard', href: '/' },
			{ label: 'Projects', href: '/projects' },
			{
				label: getProjectName(projectPath || ''),
				href: `/projects/${encodedName}`
			}
		];

		if (isSubagentSession(entity)) {
			return [
				...base,
				{
					label: parentSessionSlug || sessionSlug,
					href: `/projects/${encodedName}/${sessionSlug}`
				},
				{ label: getAgentFullName(entity) }
			];
		}

		return [
			...base,
			{
				label:
					(entity.slug && displaySlug(entity.slug)) ||
					entity.uuid?.slice(0, 8) ||
					'Session'
			}
		];
	});

	let metadata = $derived.by(() => {
		const items: { icon: typeof Calendar; text: string; class: string }[] = [];

		const startTime = entity.start_time;
		const duration = entity.duration_seconds;
		// A running session has no end yet; its last message is not when it stopped
		const isRunning = !!liveStatus && liveStatus.status !== 'ended';
		const endTime = isRunning ? null : entity.end_time;

		if (startTime) {
			items.push({ icon: Calendar, text: formatTimeRange(startTime, endTime), class: '' });
		}
		if (duration) {
			// Duration is active time (idle gaps capped), so say so and give the wall-clock span when they differ
			const capped =
				!!startTime &&
				!!entity.end_time &&
				activeTimeWasCapped(startTime, entity.end_time, duration);
			items.push({
				icon: Clock,
				text: capped
					? `${formatDuration(duration)} active over ${formatWallClock(startTime!, entity.end_time!)}`
					: `${formatDuration(duration)} active`,
				class: ''
			});
		}
		if (entity.git_branches?.length) {
			items.push({ icon: GitBranch, text: entity.git_branches.join(', '), class: '' });
		}
		if (isMainSession(entity) && entity.models_used?.length) {
			const models = [...new Set(entity.models_used.map(getModelDisplayName))];
			items.push({ icon: Sparkles, text: models.join(' + '), class: '' });
		}
		// The title is the agent's name, so the full id is listed here for copying.
		if (isSubagentSession(entity) && title !== entity.agent_id) {
			items.push({ icon: Hash, text: entity.agent_id, class: 'font-mono break-all' });
		}

		return items;
	});

	// Subagent type badge (only for subagents)
	function getTypeIcon(type: string | null | undefined) {
		switch (type) {
			case 'Explore':
				return Search;
			case 'Plan':
				return FileText;
			case 'Bash':
				return Terminal;
			case 'Claude Tax':
				return Zap;
			// System agents (auto-spawned by Claude Code)
			case 'acompact':
				return Minimize2; // Context compaction/cleanup
			case 'aprompt_suggestion':
				return MessageCircle; // AI-powered suggestions
			default:
				return Bot;
		}
	}

	// The agent's own colour first, so the page matches its timeline badge and subagent card.
	let colorVars = $derived(
		isSubagentSession(entity)
			? getAgentColorVars(entity.color, effectiveSubagentType, entity.name)
			: null
	);
	let typeIcon = $derived(isSubagentSession(entity) ? getTypeIcon(effectiveSubagentType) : null);

	// Copy action state for session ID actions
	type CopyTarget = 'uuid';
	let copiedTarget = $state<CopyTarget | null>(null);
	let copyTimeout: ReturnType<typeof setTimeout> | null = null;

	async function handleCopy(target: CopyTarget, text: string) {
		await copyToClipboard(text);
		if (copyTimeout) clearTimeout(copyTimeout);
		copiedTarget = target;
		copyTimeout = setTimeout(() => {
			copiedTarget = null;
		}, 350);
	}

	// UUID is only present on main sessions (SessionDetail), not subagents.
	let mainSessionUuid = $derived(isSubagentSession(entity) ? null : entity.uuid);

	// Resume button: mirrors SessionCard's showResumeChip — hide it while the
	// session is actively running (the focus button above already covers
	// that terminal) and show it once it's waiting/stopped/stale/ended, or
	// when the session was never tracked live at all.
	let showResume = $derived(
		!liveStatus || !['active', 'idle', 'starting'].includes(liveStatus.status)
	);
</script>

<!-- A failed ending gets the banner below the title; a resumed limit stays a quiet note here -->
{#snippet endedBy()}
	{#if !entity.ended_by && (entity.limit_hit_count ?? 0) > 0}
		<span class="text-xs text-[var(--text-muted)]">
			hit limit {entity.limit_hit_count}×, resumed
		</span>
	{/if}
{/snippet}

{#snippet endingNotice()}
	{#if ending}
		<div
			role="status"
			class="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border px-4 py-2.5 text-sm {ending.tone ===
			'warning'
				? 'border-[var(--warning)]/40 bg-[var(--warning-subtle)] text-[var(--warning)]'
				: 'border-[var(--error)]/40 bg-[var(--error-subtle)] text-[var(--error)]'}"
		>
			{#if entity.ended_by === 'limit'}
				<Hourglass size={16} strokeWidth={2} class="shrink-0" aria-hidden="true" />
			{:else if entity.ended_by === 'refusal'}
				<Ban size={16} strokeWidth={2} class="shrink-0" aria-hidden="true" />
			{:else}
				<CloudOff size={16} strokeWidth={2} class="shrink-0" aria-hidden="true" />
			{/if}
			<span class="font-semibold">{ending.headline}</span>
			{#if ending.detail}
				<span class="min-w-0 text-[var(--text-secondary)] [overflow-wrap:anywhere]"
					>{ending.detail}</span
				>
			{/if}
			{#if entity.ended_at && onJumpTo}
				<button
					type="button"
					class="ml-auto font-medium whitespace-nowrap hover:underline"
					onclick={() => onJumpTo?.(entity.ended_at!)}
				>
					Show where →
				</button>
			{/if}
		</div>
	{/if}
{/snippet}

<!-- Agent Session Header with colored background -->
{#if isSubagentSession(entity) && colorVars}
	<div
		class="rounded-lg p-4 -mx-4 mb-4"
		style="background: {colorVars.subtle}; border: 1px solid color-mix(in srgb, {colorVars.color} 20%, transparent);"
	>
		<div class="space-y-4">
			<!-- Header Row -->
			<PageHeader {title} {breadcrumbs} {subtitle} {metadata} class="mb-0">
				{#snippet badges()}
					{#if effectiveSubagentType && typeIcon && !titleIsType}
						{@const TypeIconComponent = typeIcon}
						<a
							href="/agents/{encodeURIComponent(
								effectiveSubagentType
							)}?tab=history&project={encodeURIComponent(encodedName)}"
							class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full transition-opacity hover:opacity-80"
							style="background: color-mix(in srgb, {colorVars.color} 15%, var(--bg-base)); border: 1px solid color-mix(in srgb, {colorVars.color} 40%, transparent);"
							title="View all sessions using {getSubagentTypeDisplayName(
								effectiveSubagentType
							)}"
						>
							<TypeIconComponent
								size={14}
								strokeWidth={2}
								style="color: {colorVars.color}"
							/>
							<span class="text-xs font-medium" style="color: {colorVars.color}">
								{getSubagentTypeDisplayName(effectiveSubagentType)}
							</span>
						</a>
					{/if}
					{#each agentTags as tag, i (i)}
						<span
							class="rounded bg-[var(--bg-base)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--text-secondary)] [overflow-wrap:anywhere]"
						>
							{tag}
						</span>
					{/each}
					{@render endedBy()}
				{/snippet}
				{#snippet headerRight()}
					<div class="flex items-center gap-2">
						{#if showRefreshIndicator}
							<div
								class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[var(--info)]/10 border border-[var(--info)]/30"
								title="Syncing live data..."
								transition:fade={{ duration: 200 }}
							>
								<RefreshCw
									size={12}
									strokeWidth={2.5}
									class="text-[var(--info)] animate-spin"
								/>
								<span class="text-xs font-medium text-[var(--info)]">
									Syncing
								</span>
							</div>
						{/if}
						<!-- Show subagent's own status (running/completed/error), not parent session's -->
						{#if subagentLiveStatus}
							{@const displayStatus =
								enhancedSubagentStatus || subagentLiveStatus.status}
							{@const config =
								displayStatus === 'active'
									? statusConfig['active']
									: displayStatus === 'idle'
										? statusConfig['idle']
										: subagentStatusConfig[subagentLiveStatus.status]}
							<div
								class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full"
								style="background: color-mix(in srgb, {config.color} 10%, transparent); border: 1px solid color-mix(in srgb, {config.color} 30%, transparent);"
								title="Agent status: {subagentLiveStatus.status}"
							>
								<span
									class="w-2 h-2 rounded-full"
									class:animate-pulse={config.pulse}
									style="background: {config.color}"
								></span>
								<span
									class="text-xs font-medium uppercase tracking-wide"
									style="color: {config.textColor ?? config.color}"
								>
									{config.label}
								</span>
							</div>
						{/if}
					</div>
				{/snippet}
			</PageHeader>

			{@render endingNotice()}

			<!-- Navigation Links -->
			<div class="flex items-center gap-2">
				<a
					href="/projects/{encodedName}/{sessionSlug}?tab=agents"
					class="inline-flex items-center gap-2 px-3 py-1.5 text-sm font-medium rounded-md border transition-colors hover:opacity-90"
					style="background: color-mix(in srgb, {colorVars.color} 10%, var(--bg-base)); border-color: color-mix(in srgb, {colorVars.color} 30%, transparent); color: {colorVars.color};"
				>
					<ArrowLeft size={16} strokeWidth={2} />
					Back to Session
				</a>
				{#if effectiveSubagentType}
					<a
						href="/agents/{encodeURIComponent(
							effectiveSubagentType
						)}?tab=history&project={encodeURIComponent(encodedName)}"
						class="inline-flex items-center gap-2 px-3 py-1.5 text-sm font-medium rounded-md border transition-colors hover:opacity-90"
						style="background: color-mix(in srgb, {colorVars.color} 10%, var(--bg-base)); border-color: color-mix(in srgb, {colorVars.color} 30%, transparent); color: {colorVars.color};"
					>
						<Bot size={16} strokeWidth={2} />
						All {getSubagentTypeDisplayName(effectiveSubagentType)} Sessions
					</a>
				{/if}
			</div>
		</div>
	</div>
{:else}
	<!-- Regular Session Header -->
	<div class="space-y-4">
		<PageHeader {title} {breadcrumbs} {subtitle} {metadata} class="mb-0">
			{#snippet badges()}
				<!-- Badges Container - keeps slug and compaction badges side by side -->
				<div class="flex items-center gap-2 flex-wrap">
					<!-- Live-sync spinner — ambient "this view is updating" signal, kept
					     beside the title rather than crowding the action row. -->
					{#if showRefreshIndicator}
						<span
							class="inline-flex items-center justify-center p-1 rounded-full bg-[var(--info)]/10 text-[var(--info)]"
							title="Syncing live session data…"
							transition:fade={{ duration: 200 }}
						>
							<RefreshCw size={14} strokeWidth={2.5} class="animate-spin" />
						</span>
					{/if}
					{@render endedBy()}
					<!-- Compaction Badge (if session was compacted) -->
					{#if isMainSession(entity) && entity.was_compacted}
						{@const compactionCount = entity.compaction_summary_count || 1}
						{@const lastCompaction =
							entity.compaction_summaries?.[entity.compaction_summaries.length - 1]}
						{@const trigger =
							typeof lastCompaction === 'object' ? lastCompaction?.trigger : null}
						{@const preTokens =
							typeof lastCompaction === 'object' ? lastCompaction?.pre_tokens : null}
						<div
							class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[var(--nav-orange-subtle)] border border-[var(--nav-orange)]/30"
							title="Context was compacted {compactionCount} time{compactionCount > 1
								? 's'
								: ''}{trigger ? ` (${trigger})` : ''}{preTokens
								? ` - ${formatTokens(preTokens)} tokens before`
								: ''}"
						>
							<Zap size={12} strokeWidth={2} class="text-[var(--nav-orange)]" />
							<span class="text-xs font-medium text-[var(--nav-orange)]">
								{#if trigger === 'auto'}
									Auto Compacted
								{:else if trigger === 'manual'}
									Compacted
								{:else}
									Compacted
								{/if}
								{#if compactionCount > 1}
									<span class="opacity-70">×{compactionCount}</span>
								{/if}
							</span>
						</div>
					{/if}
					<!-- Desktop Badge (if session is from Claude Desktop) -->
					{#if isMainSession(entity) && entity.session_source === 'desktop'}
						<div
							class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[var(--bg-muted)] border border-[var(--border)]"
							title="Claude Desktop session"
						>
							<Monitor
								size={12}
								strokeWidth={2}
								class="text-[var(--text-secondary)]"
							/>
							<span class="text-xs font-medium text-[var(--text-secondary)]"
								>Desktop</span
							>
						</div>
					{/if}
					{#if isMainSession(entity) && entity.machine}
						<div
							class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[var(--bg-muted)] border border-[var(--border)]"
							title={`Synced from ${entity.machine}`}
						>
							<Laptop
								size={12}
								strokeWidth={2}
								class="text-[var(--text-secondary)]"
							/>
							<span
								class="text-xs font-medium text-[var(--text-secondary)] max-w-[12rem] truncate"
								>{entity.machine}</span
							>
						</div>
					{/if}
				</div>
			{/snippet}
			{#snippet headerRight()}
				<div class="flex flex-wrap items-center gap-2">
					{#if liveStatus && liveStatus.status !== 'ended'}
						{@const config = statusConfig[liveStatus.status]}
						<div
							class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full"
							style="background: color-mix(in srgb, {config.color} 10%, transparent); border: 1px solid color-mix(in srgb, {config.color} 30%, transparent);"
							title={liveStatus.status === 'interrupted'
								? (stopErrorReason(liveStatus.stop_error) ?? undefined)
								: undefined}
						>
							<span
								class="w-2 h-2 rounded-full"
								class:animate-pulse={config.pulse}
								style="background: {config.color}"
							></span>
							<span
								class="text-xs font-medium uppercase tracking-wide"
								style="color: {config.textColor ?? config.color}"
							>
								{config.label}
							</span>
						</div>
					{/if}
					{#if liveStatus && liveStatus.status !== 'ended' && liveStatus.can_focus_terminal}
						<!-- Open (focus) the terminal window running this live session -->
						<TerminalFocusButton sessionId={liveStatus.session_id} variant="label" />
					{/if}
					{#if liveStatus && liveStatus.status !== 'ended' && liveStatus.can_remote_control}
						<!-- Toggle Claude Code Remote Control (reach this session from a phone) -->
						<RemoteControlToggle
							sessionId={liveStatus.session_id}
							remoteControl={liveStatus.remote_control}
							sessionStatus={liveStatus.status}
						/>
					{/if}
					{#if mainSessionUuid}
						<!-- Divider between live-session actions and copy utilities. -->
						{#if liveStatus && liveStatus.status !== 'ended' && (liveStatus.can_focus_terminal || liveStatus.can_remote_control)}
							<span class="w-px h-4 self-center bg-[var(--border)]" aria-hidden="true"
							></span>
						{/if}
						<!-- Copy session ID -->
						<button
							type="button"
							onclick={() => handleCopy('uuid', mainSessionUuid!)}
							aria-label="Copy session ID"
							class="inline-flex items-center gap-1 px-2 py-1 rounded-md text-xs text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-muted)] border border-transparent hover:border-[var(--border)] transition-colors font-mono"
							title="Copy full session ID: {mainSessionUuid}"
						>
							<Copy size={11} strokeWidth={2} />
							{#if copiedTarget === 'uuid'}
								<span>copied!</span>
							{:else}
								<span>{mainSessionUuid.slice(0, 8)}</span>
							{/if}
						</button>
						{#if showResume}
							<!-- Resume: focuses the terminal if still live, else opens a new one -->
							<ResumeSessionButton
								sessionUuid={mainSessionUuid}
								machine={isMainSession(entity) ? entity.machine : null}
							/>
						{/if}
					{/if}
				</div>
			{/snippet}
		</PageHeader>
		{@render endingNotice()}
	</div>
{/if}
