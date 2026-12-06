<script lang="ts">
	import { browser } from '$app/environment';
	import { Collapsible } from 'bits-ui';
	import {
		Wrench,
		Activity,
		Sparkles,
		Folder,
		ChevronDown,
		ChevronUp,
		ExternalLink,
		Zap,
		Tag
	} from 'lucide-svelte';
	import ExpandablePrompt from '$lib/components/ExpandablePrompt.svelte';
	import SessionChainView from '$lib/components/SessionChainView.svelte';
	import type {
		ConversationEntity,
		ToolUsage,
		ContinuationSessionInfo,
		SessionChain,
		CompactionSummary
	} from '$lib/api-types';
	import { isSubagentSession, isMainSession } from '$lib/api-types';
	import { projectHrefFromSession } from '$lib/utils/project-url';
	import { activeTimeWasCapped, formatCost, formatDuration, formatWallClock } from '$lib/utils';
	import { compactionOverview } from '$lib/utils/compaction';
	import { toolRows, toolSources, BUILT_IN, type ToolRow } from '$lib/utils/tool-groups';
	import { API_BASE } from '$lib/config';

	interface Props {
		entity: ConversationEntity;
		toolsArray: ToolUsage[];
		totalToolCalls: number;
		projectEncoded: string;
		// Continuation session linking (sessions only)
		continuationSession?: ContinuationSessionInfo | null;
		continuationLoading?: boolean;
		continuationError?: string | null;
		tasksDone?: number;
		tasksTotal?: number;
		/** Opens a tab from a summary cell; `at` also scrolls the conversation to the event at that time. */
		onNavigate?: (tab: string, at?: string) => void;
	}

	let {
		entity,
		toolsArray,
		totalToolCalls,
		projectEncoded,
		continuationSession = null,
		continuationLoading = false,
		continuationError = null,
		tasksDone = 0,
		tasksTotal = 0,
		onNavigate
	}: Props = $props();

	interface SummaryCell {
		label: string;
		value: string;
		sub?: string;
		tab?: string;
		title?: string;
	}

	// The answers people open a session for, in one row; each cell opens the tab with the detail
	let summaryCells = $derived.by<SummaryCell[]>(() => {
		const main = isMainSession(entity);
		const subCost = main ? entity.subagent_cost || 0 : 0;
		const cells: SummaryCell[] = [
			{
				label: 'Est. cost',
				value: formatCost((entity.total_cost || 0) + subCost),
				sub: subCost > 0 ? `incl. ${formatCost(subCost)} subagents` : 'API pricing',
				tab: 'analytics',
				title: 'At pay-as-you-go API prices, not your subscription'
			}
		];
		const capped =
			!!entity.start_time &&
			!!entity.end_time &&
			activeTimeWasCapped(entity.start_time, entity.end_time, entity.duration_seconds);
		cells.push({
			label: 'Active time',
			value: formatDuration(entity.duration_seconds),
			sub: capped
				? `over ${formatWallClock(entity.start_time!, entity.end_time!)}`
				: undefined,
			title: 'Time between messages, with long idle gaps left out'
		});
		cells.push({
			label: 'Messages',
			value: entity.message_count.toLocaleString(),
			tab: 'timeline'
		});
		if (main && entity.subagent_count) {
			cells.push({
				label: 'Subagents',
				value: String(entity.subagent_count),
				sub: subCost > 0 ? formatCost(subCost) : undefined,
				tab: 'agents'
			});
		}
		if (!main) {
			cells.push({ label: 'Tool calls', value: String(totalToolCalls), tab: 'analytics' });
		}
		if (tasksTotal > 0) {
			cells.push({
				label: 'Tasks',
				value: `${tasksDone}/${tasksTotal}`,
				sub: tasksDone === tasksTotal ? 'all done' : `${tasksTotal - tasksDone} open`,
				tab: 'tasks'
			});
		}
		return cells;
	});

	const summaryCols: Record<number, string> = {
		3: 'grid-cols-3',
		4: 'grid-cols-2 sm:grid-cols-4',
		5: 'grid-cols-2 sm:grid-cols-3 lg:grid-cols-5'
	};

	// Overview totals include subagents; the split keeps them comparable with Analytics' own scope
	let subagentToolCalls = $derived(
		Math.max(
			0,
			totalToolCalls - toolsArray.reduce((sum, t) => sum + (t.by_session ?? t.count), 0)
		)
	);

	// Session context (summaries) expansion state
	let isContextExpanded = $state(false);
	const MAX_CONTEXT_PREVIEW = 3;
	const TOP_TOOLS = 8;
	let showAllTools = $state(false);

	// Session chain state
	let sessionChain = $state<SessionChain | null>(null);

	// Fetch session chain only when the session actually belongs to one
	$effect(() => {
		if (!browser) return;
		if (!entity || isSubagentSession(entity) || entity.has_chain === false) {
			sessionChain = null;
			return;
		}

		const uuid = entity.uuid;

		fetch(`${API_BASE}/sessions/${uuid}/chain`)
			.then((res) => {
				if (!res.ok) throw new Error('Failed to fetch chain');
				return res.json();
			})
			.then((data: SessionChain) => {
				sessionChain = data;
			})
			.catch(() => {
				sessionChain = null;
			});
	});
</script>

{#snippet toolBars(tools: ToolRow[], most: number, withSource: boolean)}
	<ul class="mt-3 space-y-1.5">
		{#each tools as row (row.name)}
			<li
				class="grid grid-cols-[minmax(0,13rem)_minmax(3rem,1fr)_2.5rem] items-center gap-3 text-xs"
				title={row.name}
			>
				<span class="truncate">
					<span class="font-medium text-[var(--text-primary)]">{row.label}</span>
					{#if withSource && row.source !== BUILT_IN}
						<span class="text-[var(--text-muted)]">{row.source}</span>
					{/if}
				</span>
				<span
					class="h-1.5 overflow-hidden rounded-full bg-[var(--bg-muted)]"
					aria-hidden="true"
				>
					<span
						class="block h-full rounded-full bg-[var(--accent)]/60"
						style="width: {Math.max(2, (row.count / most) * 100)}%"
					></span>
				</span>
				<span class="text-right tabular-nums text-[var(--text-secondary)]">{row.count}</span
				>
			</li>
		{/each}
	</ul>
{/snippet}

{#snippet summaryCell(cell: SummaryCell)}
	<div class="text-[11px] uppercase tracking-wide text-[var(--text-muted)]">{cell.label}</div>
	<div class="mt-1 text-xl font-semibold tabular-nums text-[var(--text-primary)]">
		{cell.value}
	</div>
	{#if cell.sub}
		<div class="mt-0.5 truncate text-xs text-[var(--text-muted)]">{cell.sub}</div>
	{/if}
{/snippet}

<div class="space-y-6 animate-fade-in">
	<!-- Summary strip -->
	<div class="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--bg-base)]">
		<div
			class="-mr-px -mb-px grid {summaryCols[summaryCells.length] ??
				'grid-cols-2 sm:grid-cols-3'}"
		>
			{#each summaryCells as cell (cell.label)}
				{#if cell.tab && onNavigate}
					<button
						type="button"
						onclick={() => onNavigate?.(cell.tab!)}
						title={cell.title ?? `Open ${cell.label.toLowerCase()}`}
						class="flex min-w-0 flex-col items-stretch justify-start border-r border-b border-[var(--border)] px-4 py-3 text-left transition-colors hover:bg-[var(--bg-subtle)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[var(--accent)]"
					>
						{@render summaryCell(cell)}
					</button>
				{:else}
					<div
						class="min-w-0 border-r border-b border-[var(--border)] px-4 py-3"
						title={cell.title}
					>
						{@render summaryCell(cell)}
					</div>
				{/if}
			{/each}
		</div>
	</div>
	<!-- Initial Prompt -->
	{#if entity.initial_prompt}
		<ExpandablePrompt
			prompt={entity.initial_prompt}
			imageAttachments={isMainSession(entity) ? entity.initial_prompt_images : undefined}
		/>
	{/if}

	<!-- Continuation Session Indicator (sessions only) -->
	{#if isMainSession(entity) && entity.is_continuation_marker}
		<div class="rounded-lg border border-[var(--border)] bg-[var(--bg-base)] p-4">
			<div class="flex items-center gap-3">
				<Activity size={16} strokeWidth={2} class="shrink-0 text-[var(--text-muted)]" />
				<div>
					<h3 class="text-sm font-medium text-[var(--text-primary)]">
						Session Continuation Marker
					</h3>
					<p class="text-xs text-[var(--text-muted)] mt-0.5">
						This session was continued in a new session. This file contains {entity.file_snapshot_count ||
							0} file backup checkpoints tracking file changes for undo/redo functionality.
					</p>
				</div>
			</div>
			{#if entity.message_type_breakdown}
				<div class="mt-3 flex items-center gap-4 text-xs text-[var(--text-muted)]">
					<span
						>Snapshots: <span class="font-mono text-[var(--text-secondary)]"
							>{entity.message_type_breakdown.file_history_snapshot || 0}</span
						></span
					>
					<span
						>Summaries: <span class="font-mono text-[var(--text-secondary)]"
							>{entity.message_type_breakdown.summary || 0}</span
						></span
					>
				</div>
			{/if}

			<!-- View Continuation Link -->
			{#if continuationLoading}
				<div class="mt-3 text-xs text-[var(--text-muted)]">
					Loading continuation session...
				</div>
			{:else if continuationSession}
				<!-- Always use UUID for continuation links - they share slugs with parent session -->
				<a
					href={projectHrefFromSession(
						continuationSession,
						`/${continuationSession.session_uuid.slice(0, 8)}`
					)}
					class="
						mt-3 inline-flex items-center gap-1.5
						px-3 py-1.5
						text-xs font-medium
						rounded-md border
						bg-[var(--accent-subtle)] border-[var(--accent)]/40 text-[var(--accent)]
						hover:bg-[var(--accent)]/20 hover:border-[var(--accent)]/60
						transition-colors
					"
				>
					<ExternalLink size={14} strokeWidth={2} />
					View Continuation Session
				</a>
			{:else if continuationError}
				<div class="mt-3 text-xs text-[var(--text-muted)] italic">
					Could not find the continuation session
				</div>
			{/if}
		</div>
	{/if}

	<!-- Project Context (sessions only - summaries from PREVIOUS sessions) -->
	{#if isMainSession(entity) && entity.project_context_summaries && entity.project_context_summaries.length > 0}
		{@const needsExpansion = entity.project_context_summaries.length > MAX_CONTEXT_PREVIEW}
		{@const displayedSummaries = isContextExpanded
			? entity.project_context_summaries
			: entity.project_context_summaries.slice(0, MAX_CONTEXT_PREVIEW)}
		<div class="rounded-lg border border-[var(--border)] bg-[var(--bg-base)] p-4">
			<div class="flex items-center gap-2 mb-2">
				<Sparkles size={15} strokeWidth={2} class="shrink-0 text-[var(--text-muted)]" />
				<h3 class="text-sm font-medium text-[var(--text-primary)]">Project Context</h3>
				<span class="text-xs text-[var(--text-muted)]"> (from previous sessions) </span>
				{#if needsExpansion}
					<span class="text-xs text-[var(--text-muted)]">
						&middot; {entity.project_context_summaries.length} summaries
					</span>
				{/if}
			</div>

			<Collapsible.Root open={isContextExpanded}>
				<div class="space-y-1.5">
					{#each displayedSummaries as summary, i}
						<p
							class="text-sm text-[var(--text-secondary)] leading-relaxed {i === 0
								? ''
								: 'border-t border-[var(--border)]/50 pt-1.5'}"
						>
							{summary}
						</p>
					{/each}
				</div>
			</Collapsible.Root>

			{#if needsExpansion}
				<div class="flex justify-center mt-3">
					<button
						onclick={() => (isContextExpanded = !isContextExpanded)}
						class="
							p-1.5
							text-[var(--accent)]
							hover:bg-[var(--accent-subtle)]
							rounded-full
							transition-colors
							focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)] focus-visible:ring-offset-2 focus-visible:ring-offset-[var(--bg-base)]
						"
						aria-expanded={isContextExpanded}
						aria-label={isContextExpanded ? 'Collapse context' : 'Expand context'}
					>
						{#if isContextExpanded}
							<ChevronUp size={18} strokeWidth={2.5} />
						{:else}
							<ChevronDown size={18} strokeWidth={2.5} />
						{/if}
					</button>
				</div>
			{/if}
		</div>
	{/if}

	<!-- Additional Session Titles (only show if there are multiple titles beyond the header) -->
	{#if isMainSession(entity) && entity.session_titles && entity.session_titles.length > 1}
		<div class="rounded-lg border border-[var(--border)] bg-[var(--bg-base)] p-4">
			<div class="flex items-center gap-2 mb-2">
				<Tag size={15} strokeWidth={2} class="shrink-0 text-[var(--text-muted)]" />
				<h3 class="text-sm font-medium text-[var(--text-primary)]">
					Additional Titles ({entity.session_titles.length - 1})
				</h3>
			</div>
			<div class="space-y-1.5">
				{#each entity.session_titles.slice(1) as title}
					<p class="text-sm text-[var(--text-secondary)] leading-relaxed">
						{title}
					</p>
				{/each}
			</div>
		</div>
	{/if}

	<!-- Compactions: one line, each size a link to where it happened in the conversation -->
	{#if isMainSession(entity) && entity.was_compacted}
		{@const c = compactionOverview(
			entity.compaction_summaries ?? [],
			entity.compaction_summary_count
		)}
		<div class="rounded-lg border border-[var(--border)] bg-[var(--bg-base)] p-4">
			<p
				class="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-sm text-[var(--text-secondary)]"
			>
				<!-- Compaction is a state, so its marker keeps the compaction colour -->
				<Zap size={15} strokeWidth={2} class="mr-0.5 shrink-0 text-[var(--nav-orange)]" />
				<span class="font-medium text-[var(--text-primary)]">Compacted {c.count}×</span>
				{#if c.triggers}
					<span class="text-[var(--text-muted)]">({c.triggers})</span>
				{/if}
				{#if c.points.length}
					<span class="text-[var(--text-muted)]">at</span>
					{#each c.points as point, i (i)}
						{#if i > 0}<span class="text-[var(--text-faint)]" aria-hidden="true">·</span
							>{/if}
						{#if point.at && onNavigate}
							<button
								type="button"
								class="font-medium tabular-nums text-[var(--accent)] hover:underline"
								title="Show this compaction in the conversation"
								onclick={() => onNavigate?.('timeline', point.at ?? undefined)}
								>{point.label}</button
							>
						{:else}
							<span class="tabular-nums">{point.label}</span>
						{/if}
					{/each}
					<span class="text-[var(--text-muted)]">tokens</span>
				{/if}
			</p>
			{#each c.summaries as summary, i (i)}
				<p class="mt-2 text-sm leading-relaxed text-[var(--text-secondary)]">{summary}</p>
			{/each}
		</div>
	{/if}

	<!-- Session Chain View (shows related sessions) -->
	{#if sessionChain && sessionChain.total_sessions > 1}
		<SessionChainView chain={sessionChain} {projectEncoded} />
	{/if}

	<!-- Working Directories -->
	{#if entity.working_directories?.length}
		<div class="w-full rounded-lg border border-[var(--border)] bg-[var(--bg-base)] p-4">
			<div class="flex items-center gap-2 mb-3">
				<Folder size={15} strokeWidth={2} class="shrink-0 text-[var(--text-muted)]" />
				<h3 class="text-sm font-medium text-[var(--text-primary)]">Working Directories</h3>
			</div>
			<div class="space-y-1.5">
				{#each entity.working_directories as dir}
					<div
						class="
							flex items-center gap-2
							px-2.5 py-1.5
							bg-[var(--bg-muted)]
							rounded-md
							group
						"
					>
						<span class="text-[var(--text-faint)] text-xs">></span>
						<p
							class="font-mono text-xs text-[var(--text-secondary)] group-hover:text-[var(--text-primary)] transition-colors break-all"
							title={dir}
						>
							{dir}
						</p>
					</div>
				{/each}
			</div>
		</div>
	{/if}

	<!-- Tools: the most used as bars, the rest one click away, grouped by where they come from -->
	{#if toolsArray.length > 0}
		{@const rows = toolRows(toolsArray)}
		{@const sources = toolSources(rows)}
		{@const most = rows[0]?.count || 1}
		<div class="rounded-lg border border-[var(--border)] bg-[var(--bg-base)] p-4">
			<div class="flex flex-wrap items-baseline gap-x-2 gap-y-1">
				<Wrench
					size={15}
					strokeWidth={2}
					class="shrink-0 self-center text-[var(--text-muted)]"
				/>
				<h3 class="text-sm font-medium text-[var(--text-primary)]">Tools Used</h3>
				<span class="text-xs text-[var(--text-muted)]">
					{totalToolCalls} calls{subagentToolCalls > 0
						? `, ${subagentToolCalls} by subagents`
						: ''}
				</span>
			</div>
			{#if sources.length > 1}
				<p class="mt-1 text-xs text-[var(--text-muted)]">
					{#each sources as group, i (group.source)}
						{#if i > 0}{' · '}{/if}
						<span class="whitespace-nowrap"
							><span class="text-[var(--text-secondary)]">{group.source}</span>
							{group.tools.length}
							{group.tools.length === 1 ? 'tool' : 'tools'}, {group.calls}
							{group.calls === 1 ? 'call' : 'calls'}</span
						>
					{/each}
				</p>
			{/if}
			{#if showAllTools}
				{#each sources as group (group.source)}
					<h4 class="mt-4 text-xs font-medium text-[var(--text-secondary)]">
						{group.source}
						<span class="font-normal text-[var(--text-muted)]"
							>· {group.calls} calls</span
						>
					</h4>
					{@render toolBars(group.tools, most, false)}
				{/each}
			{:else}
				{@render toolBars(rows.slice(0, TOP_TOOLS), most, sources.length > 1)}
			{/if}
			{#if rows.length > TOP_TOOLS}
				<button
					type="button"
					class="mt-3 text-xs font-medium text-[var(--accent)] hover:underline"
					onclick={() => (showAllTools = !showAllTools)}
					aria-expanded={showAllTools}
				>
					{showAllTools ? `Show the top ${TOP_TOOLS}` : `Show all ${rows.length} tools`}
				</button>
			{/if}
		</div>
	{/if}
</div>
