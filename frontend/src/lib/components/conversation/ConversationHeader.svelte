<script lang="ts">
	import { stopErrorReason } from '$lib/live-session-config';
	import {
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
		Hourglass,
		Ban,
		CloudOff
	} from 'lucide-svelte';
	import TerminalFocusButton from '$lib/components/TerminalFocusButton.svelte';
	import ResumeSessionButton from '$lib/components/ResumeSessionButton.svelte';
	import ModelBadge from '$lib/components/ModelBadge.svelte';
	import { agentModels } from '$lib/utils/model-names';
	import { endingBanner } from '$lib/utils/endedBy';
	import { getNow } from '$lib/stores/clock.svelte';
	import RemoteControlToggle from '$lib/components/RemoteControlToggle.svelte';
	import type { ConversationEntity, LiveSessionSummary } from '$lib/api-types';
	import { isSubagentSession, isMainSession } from '$lib/api-types';
	import {
		activeTimeWasCapped,
		formatDuration,
		formatTimeRange,
		formatWallClock,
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
		getTeamTag
	} from '$lib/utils/agent-identity';
	import { stateWords } from '$lib/components/timeline/conversation-turns';

	interface Props {
		entity: ConversationEntity;
		encodedName: string;
		sessionSlug: string;
		projectPath?: string;
		parentSessionSlug?: string;
		liveStatus?: LiveSessionSummary | null;
		/** Opens the conversation at this time: the banner's "Show where" */
		onJumpTo?: (at: string) => void;
		/** Opens the conversation at what the session waits for */
		onShowWaiting?: () => void;
	}

	let {
		entity,
		encodedName,
		sessionSlug,
		projectPath,
		parentSessionSlug,
		liveStatus,
		onJumpTo,
		onShowWaiting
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

	// True for as long as this view updates itself, not once per poll, so the label
	// does not flip every second
	let isSyncing = $derived.by(() => {
		if (!liveStatus || liveStatus.status === 'ended') return false;
		if (!isSubagentSession(entity)) return true;
		const agent = liveStatus.subagents?.[entity.agent_id];
		return !agent || agent.status === 'running';
	});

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
	// Title: the name you gave it, else its title, its prompt's first line, its slug or id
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
			entity.session_name,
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

	// The team tag, worded like the subagent card and the timeline spawn card.
	let agentTags = $derived.by<string[]>(() => {
		if (!isSubagentSession(entity)) return [];
		return [getTeamTag(entity.team_name)].filter((tag): tag is string => !!tag);
	});

	// Most used first; a subagent shows what ran, not what it was asked to use
	let modelIds = $derived(
		isSubagentSession(entity) ? agentModels(entity) : (entity.models_used ?? [])
	);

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
					label: displaySlug(parentSessionSlug || sessionSlug),
					href: `/projects/${encodedName}/${sessionSlug}`
				},
				{ label: getAgentFullName(entity) }
			];
		}

		return [...base, { label: title }];
	});

	// A running session has no end yet; its last message is not when it stopped
	const isRunning = $derived(!!liveStatus && liveStatus.status !== 'ended');

	// Duration is active time (idle gaps capped), so say so and give the wall-clock span when they differ
	let activeText = $derived.by(() => {
		const { start_time: start, end_time: end, duration_seconds: duration } = entity;
		if (!duration) return null;
		return start && end && activeTimeWasCapped(start, end, duration)
			? `${formatDuration(duration)} active over ${formatWallClock(start, end)}`
			: `${formatDuration(duration)} active`;
	});

	let branchText = $derived.by(() => {
		const [branch, ...others] = entity.git_branches ?? [];
		if (!branch) return null;
		return others.length ? `${branch} +${others.length} more` : branch;
	});

	let timeRange = $derived(
		entity.start_time
			? formatTimeRange(entity.start_time, isRunning ? null : entity.end_time)
			: null
	);

	// A subagent's state is its own, not its parent's
	let subagentState = $derived.by(() => {
		if (!subagentLiveStatus) return null;
		const shown = enhancedSubagentStatus || subagentLiveStatus.status;
		if (shown === 'active') return 'Running';
		return shown.charAt(0).toUpperCase() + shown.slice(1);
	});
	let stateText = $derived(
		isSubagentSession(entity)
			? (subagentState ?? stateWords(null, entity.end_time))
			: stateWords(liveStatus?.status ?? null, entity.end_time)
	);
	let waiting = $derived(!isSubagentSession(entity) && liveStatus?.status === 'waiting');
	let stateTitle = $derived(
		liveStatus?.status === 'interrupted'
			? (stopErrorReason(liveStatus.stop_error) ?? undefined)
			: undefined
	);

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

<!-- A failed ending gets a banner below the header -->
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

<!-- One slim header: what it is, its state and its terminal; everything else on one quiet line -->
<header class="space-y-1">
	<div class="flex min-h-7 items-center gap-3 max-lg:flex-wrap">
		<h1
			class="min-w-0 truncate text-base font-semibold text-[var(--text-primary)] max-lg:grow max-lg:basis-40"
			{title}
		>
			{title}
		</h1>
		<div
			class="flex items-center gap-3 text-[13px] text-[var(--text-muted)] max-lg:order-last max-lg:w-full max-lg:flex-wrap max-md:text-sm lg:grow lg:whitespace-nowrap"
		>
			<ModelBadge models={modelIds} max={4} />
			{#if activeText}<span>{activeText}</span>{/if}
			{#if branchText}
				<span class="max-w-[18rem] truncate" title={entity.git_branches?.join('\n')}
					>{branchText}</span
				>
			{/if}
		</div>
		<!-- One size for the short states and the button, so a change of state wraps nothing anew -->
		{#if stateText}
			<div
				data-state-slot
				class="ml-auto flex min-h-7 min-w-28 shrink-0 items-center justify-end text-[13px] max-md:min-h-11 max-md:text-sm"
			>
				{#if waiting}
					<button
						type="button"
						class="min-h-7 font-semibold text-[var(--info)] underline max-md:min-h-11"
						onclick={() => onShowWaiting?.()}>{stateText}</button
					>
				{:else}
					<span class="text-[var(--text-muted)]" title={stateTitle}>{stateText}</span>
				{/if}
			</div>
		{/if}
		{#if !isSubagentSession(entity) && isRunning && liveStatus?.can_focus_terminal}
			<TerminalFocusButton sessionId={liveStatus.session_id} variant="label" />
		{/if}
	</div>

	<div
		class="flex min-h-6 flex-wrap items-center gap-x-3 gap-y-1 text-xs text-[var(--text-muted)] max-md:text-sm"
	>
		<nav aria-label="Breadcrumb" class="flex min-w-0 flex-wrap items-center gap-x-1.5">
			{#each breadcrumbs.slice(0, -1) as crumb, i (i)}
				{#if i > 0}<span aria-hidden="true">/</span>{/if}
				<a
					href={'href' in crumb ? crumb.href : undefined}
					class="min-w-0 [overflow-wrap:anywhere] hover:text-[var(--text-primary)] max-md:py-3"
					>{crumb.label}</a
				>
			{/each}
		</nav>
		<!-- Always here, so a change of state never moves the line -->
		<span
			class="inline-flex min-w-16 items-center gap-1.5"
			title={isSyncing
				? 'This page updates itself while the session runs'
				: 'Up to date: the session is not running'}
		>
			<RefreshCw
				size={12}
				strokeWidth={2}
				class="shrink-0 {isSyncing
					? 'animate-spin [animation-duration:2s] motion-reduce:animate-none'
					: ''}"
				aria-hidden="true"
			/>
			{isSyncing ? 'Syncing' : 'Synced'}
		</span>
		{#if timeRange}<span>{timeRange}</span>{/if}
		{#if !entity.ended_by && (entity.limit_hit_count ?? 0) > 0}
			<span>hit limit {entity.limit_hit_count}×, resumed</span>
		{/if}

		{#if isSubagentSession(entity)}
			{#if title !== entity.agent_id}
				<span class="break-all font-mono">{entity.agent_id}</span>
			{/if}
			{#if subtitle}
				<span class="max-w-[40ch] truncate" title={subtitle}>{subtitle}</span>
			{/if}
			{#each agentTags as tag, i (i)}
				<span class="text-[var(--text-secondary)] [overflow-wrap:anywhere]">{tag}</span>
			{/each}
			{#if effectiveSubagentType && typeIcon && !titleIsType && colorVars}
				{@const TypeIconComponent = typeIcon}
				<a
					href="/agents/{encodeURIComponent(
						effectiveSubagentType
					)}?tab=history&project={encodeURIComponent(encodedName)}"
					class="inline-flex items-center gap-1 font-medium hover:underline"
					style="color: {colorVars.color}"
					title="View all sessions using {getSubagentTypeDisplayName(
						effectiveSubagentType
					)}"
				>
					<TypeIconComponent size={12} strokeWidth={2} />
					{getSubagentTypeDisplayName(effectiveSubagentType)}
				</a>
			{/if}
			<a
				href="/projects/{encodedName}/{sessionSlug}?tab=agents"
				class="inline-flex items-center gap-1 hover:text-[var(--text-primary)] max-md:min-h-11"
			>
				<ArrowLeft size={12} strokeWidth={2} />
				All subagents
			</a>
			{#if titleIsType && effectiveSubagentType}
				<a
					href="/agents/{encodeURIComponent(
						effectiveSubagentType
					)}?tab=history&project={encodeURIComponent(encodedName)}"
					class="hover:text-[var(--text-primary)] max-md:min-h-11"
				>
					All {getSubagentTypeDisplayName(effectiveSubagentType)} sessions
				</a>
			{/if}
		{:else}
			{#if entity.session_source === 'desktop'}
				<span class="inline-flex items-center gap-1" title="Claude Desktop session">
					<Monitor size={12} strokeWidth={2} aria-hidden="true" />Desktop
				</span>
			{/if}
			{#if entity.machine}
				<span
					class="inline-flex min-w-0 items-center gap-1"
					title={`Synced from ${entity.machine}`}
				>
					<Laptop size={12} strokeWidth={2} class="shrink-0" aria-hidden="true" />
					<span class="max-w-[12rem] truncate">{entity.machine}</span>
				</span>
			{/if}
			{#if mainSessionUuid}
				<button
					type="button"
					onclick={() => handleCopy('uuid', mainSessionUuid!)}
					aria-label="Copy session ID"
					class="inline-flex min-h-6 items-center gap-1 font-mono hover:text-[var(--text-primary)] max-md:min-h-11"
					title="Copy full session ID: {mainSessionUuid}{entity.slug
						? `\nSlug: ${entity.slug}`
						: ''}"
				>
					<Copy size={11} strokeWidth={2} />
					<span>{copiedTarget === 'uuid' ? 'copied!' : mainSessionUuid.slice(0, 8)}</span>
				</button>
			{/if}
			{#if liveStatus && isRunning && liveStatus.can_remote_control}
				<!-- Toggle Claude Code Remote Control (reach this session from a phone) -->
				<RemoteControlToggle
					sessionId={liveStatus.session_id}
					remoteControl={liveStatus.remote_control}
					sessionStatus={liveStatus.status}
				/>
			{/if}
			<!-- Last, and its room held while the session works: waiting then adds no line -->
			{#if mainSessionUuid && (showResume || isRunning)}
				<span class="inline-flex" class:invisible={!showResume}>
					<!-- Resume: focuses the terminal if still live, else opens a new one -->
					<ResumeSessionButton sessionUuid={mainSessionUuid} machine={entity.machine} />
				</span>
			{/if}
		{/if}
	</div>
</header>

{@render endingNotice()}

<style>
	/* The shared buttons set their own size; on a phone each is a 44px target with 14px text */
	@media (max-width: 767px) {
		header :global(button) {
			min-height: 44px;
			font-size: 14px !important;
		}
	}
</style>
