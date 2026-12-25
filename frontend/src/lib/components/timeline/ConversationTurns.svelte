<script lang="ts">
	import { tick } from 'svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import { ChevronRight, ChevronLeft, AlertTriangle, Minimize2, Loader2 } from 'lucide-svelte';
	import type { TimelineEvent } from '$lib/api-types';
	import Modal from '$lib/components/ui/Modal.svelte';
	import { formatDate } from '$lib/utils';
	import { buildAgentHref } from '$lib/utils/agent-identity';
	import { getEventConfig, getToolIcon } from './tool-icons';
	import { getDisplayTitle, getDisplaySummary, isEventExpandable } from './timeline-display';
	import EventContent from './EventContent.svelte';
	import EventDetailTitle from './EventDetailTitle.svelte';
	import EventDetailBody from './EventDetailBody.svelte';
	import {
		groupTurns,
		summarizeSteps,
		formatOffset,
		formatSpan,
		type ConversationTurn
	} from './conversation-turns';

	interface Props {
		events: TimelineEvent[];
		/** The session is running, so a turn without an answer is still being worked on */
		isLive?: boolean;
		currentAgentId?: string | null;
		projectPath?: string | null;
		projectEncoded?: string;
		sessionSlug?: string;
		/** Scroll to the notice at this time (a compaction picked on the Overview), then call onFocused */
		focusAt?: string | null;
		onFocused?: () => void;
	}

	let {
		events,
		isLive = false,
		currentAgentId = null,
		projectPath = null,
		projectEncoded,
		sessionSlug,
		focusAt = null,
		onFocused
	}: Props = $props();

	const turns = $derived(groupTurns(events));

	let root: HTMLDivElement | undefined = $state();
	let flashAt = $state<string | null>(null);

	// Waits for the events too: the Overview can ask before the conversation has loaded
	$effect(() => {
		const at = focusAt;
		if (!at || !root || turns.length === 0) return;
		tick().then(() => {
			const el = root?.querySelector<HTMLElement>(`[data-at="${CSS.escape(at)}"]`);
			if (!el) return;
			const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
			el.scrollIntoView({ block: 'center', behavior: reduce ? 'auto' : 'smooth' });
			flashAt = at;
			setTimeout(() => (flashAt = flashAt === at ? null : flashAt), 1600);
			onFocused?.();
		});
	});
	const start = $derived(events[0]?.timestamp ?? '');

	// Folded step lists the reader opened, and long prompts or answers shown in full
	const openSteps = new SvelteSet<string>();
	const shownInFull = new SvelteSet<string>();

	function toggle(set: SvelteSet<string>, key: string) {
		if (set.has(key)) set.delete(key);
		else set.add(key);
	}

	function bodyText(event: TimelineEvent): string {
		const m = event.metadata ?? {};
		return String(m.full_text ?? m.full_content ?? event.summary ?? '');
	}

	// Long enough that the turn would push the next one off screen
	function isLong(event: TimelineEvent, maxChars: number, maxLines: number): boolean {
		const text = bodyText(event);
		return text.length > maxChars || text.split('\n').length > maxLines;
	}

	function span(from: string | undefined, to: string | undefined): string | null {
		if (!from || !to) return null;
		const seconds = (Date.parse(to) - Date.parse(from)) / 1000;
		return seconds >= 1 ? formatSpan(seconds) : null;
	}

	function plural(count: number, word: string): string {
		return `${count} ${count === 1 ? word : `${word}s`}`;
	}

	function agentHref(agentId: string): string | null {
		return buildAgentHref(projectEncoded, sessionSlug, agentId);
	}
	const mainSessionHref = $derived(
		currentAgentId && projectEncoded && sessionSlug
			? `/projects/${projectEncoded}/${sessionSlug}`
			: null
	);

	// Detail dialog, shared with the event log's look; paging walks every event that has detail
	let dialogEventId = $state<string | null>(null);
	const navigable = $derived(events.filter(isEventExpandable));
	const dialogEvent = $derived(
		dialogEventId === null ? null : (events.find((e) => e.id === dialogEventId) ?? null)
	);
	const dialogIndex = $derived(
		dialogEventId ? navigable.findIndex((e) => e.id === dialogEventId) : -1
	);

	function isLastTurn(turn: ConversationTurn): boolean {
		return turns[turns.length - 1]?.id === turn.id;
	}
</script>

{#snippet stepRow(step: TimelineEvent)}
	{@const config = getEventConfig(step.event_type)}
	{@const Icon =
		step.event_type === 'tool_call'
			? getToolIcon(step.metadata?.tool_name as string)
			: config.icon}
	{@const failed = step.metadata?.result_status === 'error'}
	{@const summary = getDisplaySummary(step)}
	{@const canOpen = isEventExpandable(step)}
	{@const rowClass = 'flex w-full min-w-0 items-center gap-2 rounded px-2 py-1 text-left text-xs'}
	{#if canOpen}
		<button
			type="button"
			onclick={() => (dialogEventId = step.id)}
			class="{rowClass} cursor-pointer hover:bg-[var(--bg-subtle)]"
		>
			{@render stepRowBody(
				step,
				Icon,
				failed ? 'text-[var(--error)]' : config.color,
				summary,
				failed
			)}
		</button>
	{:else}
		<div class={rowClass}>
			{@render stepRowBody(
				step,
				Icon,
				failed ? 'text-[var(--error)]' : config.color,
				summary,
				failed
			)}
		</div>
	{/if}
{/snippet}

{#snippet stepRowBody(
	step: TimelineEvent,
	Icon: any,
	iconColor: string,
	summary: string | null,
	failed: boolean
)}
	<Icon class="h-3.5 w-3.5 shrink-0 {iconColor}" />
	<span class="shrink-0 font-medium text-[var(--text-secondary)]">{getDisplayTitle(step)}</span>
	{#if summary}
		<span class="min-w-0 truncate font-mono text-[var(--text-muted)]">{summary}</span>
	{/if}
	{#if failed}
		<span
			class="shrink-0 rounded-full bg-[var(--error-subtle)] px-1.5 text-[10px] text-[var(--error)]"
			>error</span
		>
	{/if}
	<span
		class="ml-auto shrink-0 tabular-nums text-[var(--text-faint)]"
		title={formatDate(step.timestamp)}>{formatOffset(step.timestamp, start)}</span
	>
{/snippet}

{#snippet stepsLine(key: string, lead: string, steps: TimelineEvent[], took: string | null)}
	{@const sum = summarizeSteps(steps)}
	{@const expanded = openSteps.has(key)}
	<button
		type="button"
		aria-expanded={expanded}
		onclick={() => toggle(openSteps, key)}
		class="mt-2 flex w-full items-start gap-2 rounded-md px-2 py-1.5 text-left text-xs text-[var(--text-muted)] transition-colors hover:bg-[var(--bg-subtle)] hover:text-[var(--text-secondary)]"
	>
		<ChevronRight
			class="mt-px h-3.5 w-3.5 shrink-0 transition-transform {expanded ? 'rotate-90' : ''}"
		/>
		<span class="flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-0.5">
			<span class="font-medium text-[var(--text-secondary)]"
				>{lead}{took ? ` ${took}` : ''}</span
			>
			<span>· {plural(sum.steps, 'step')}</span>
			{#each sum.tools.slice(0, 4) as tool (tool.name)}
				<span>· {tool.name} ×{tool.count}</span>
			{/each}
			{#if sum.tools.length > 4}
				<span>· {plural(sum.tools.length - 4, 'more tool')}</span>
			{/if}
			{#if sum.subagents}
				<span>· {plural(sum.subagents, 'subagent')}</span>
			{/if}
			{#if sum.filesChanged}
				<span>· {plural(sum.filesChanged, 'file')} changed</span>
			{/if}
			{#if sum.errors}
				<span class="text-[var(--error)]">· {plural(sum.errors, 'error')}</span>
			{/if}
		</span>
	</button>
	{#if expanded}
		<ol class="ml-3.5 mt-1 space-y-0.5 border-l border-[var(--border)] pl-3">
			{#each steps as step (step.id)}
				<li>
					{#if step.event_type === 'response'}
						<div class="py-2 pr-2">
							<div
								class="mb-1 flex items-baseline gap-2 text-[11px] text-[var(--text-muted)]"
							>
								<span class="font-medium">Claude</span>
								<span class="tabular-nums" title={formatDate(step.timestamp)}
									>{formatOffset(step.timestamp, start)}</span
								>
							</div>
							<EventContent event={step} />
						</div>
					{:else}
						{@render stepRow(step)}
					{/if}
				</li>
			{/each}
		</ol>
	{/if}
{/snippet}

{#snippet speaker(who: string, event: TimelineEvent, note?: string)}
	<div class="mb-1.5 flex items-baseline gap-2 text-xs text-[var(--text-muted)]">
		<span class="font-semibold text-[var(--text-primary)]">{who}</span>
		<span class="tabular-nums" title={formatDate(event.timestamp)}
			>{formatOffset(event.timestamp, start)}</span
		>
		{#if note}
			<span class="rounded bg-[var(--bg-muted)] px-1.5 py-0.5 text-[10px]">{note}</span>
		{/if}
	</div>
{/snippet}

{#snippet clamped(event: TimelineEvent, long: boolean, maxHeight: string, more: string)}
	{@const full = shownInFull.has(event.id)}
	<div class="relative {long && !full ? `${maxHeight} overflow-hidden` : ''}">
		<EventContent {event} />
		{#if long && !full}
			<div
				class="pointer-events-none absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-[var(--bg-base)] to-transparent"
			></div>
		{/if}
	</div>
	{#if long}
		<button
			type="button"
			class="mt-1 text-xs font-medium text-[var(--accent)] hover:underline"
			onclick={() => toggle(shownInFull, event.id)}
		>
			{full ? 'Show less' : more}
		</button>
	{/if}
{/snippet}

{#snippet compactionLine(notice: TimelineEvent)}
	<Minimize2 class="h-3.5 w-3.5 shrink-0 text-[var(--nav-orange)]" />
	<span class="shrink-0">{getDisplayTitle(notice)}</span>
	{#if getDisplaySummary(notice)}
		<span class="truncate">· {getDisplaySummary(notice)}</span>
	{/if}
{/snippet}

<div class="divide-y divide-[var(--border)]" data-conversation bind:this={root}>
	{#each turns as turn (turn.id)}
		{@const promptSource = turn.prompt?.metadata?.prompt_source}
		<article class="py-5 first:pt-1" data-turn-id={turn.id}>
			{#if turn.prompt}
				{@render speaker(
					'You',
					turn.prompt,
					promptSource === 'queued'
						? 'queued'
						: promptSource === 'suggestion_accepted'
							? 'accepted suggestion'
							: undefined
				)}
				{@render clamped(
					turn.prompt,
					isLong(turn.prompt, 700, 10),
					'max-h-[12rem]',
					'Show the whole prompt'
				)}
			{/if}

			{#if turn.steps.length}
				{@render stepsLine(
					`${turn.id}:steps`,
					turn.prompt ? 'Worked' : 'Before the first prompt',
					turn.steps,
					turn.prompt
						? span(
								turn.prompt.timestamp,
								(turn.answer ?? turn.steps[turn.steps.length - 1]).timestamp
							)
						: null
				)}
			{/if}

			{#each turn.notices as notice (notice.id)}
				{#if notice.event_type === 'compaction'}
					{@const flash =
						flashAt === notice.timestamp ? 'ring-2 ring-[var(--accent)]' : ''}
					{#if isEventExpandable(notice)}
						<button
							type="button"
							onclick={() => (dialogEventId = notice.id)}
							data-at={notice.timestamp}
							class="mt-3 flex w-full min-w-0 items-center gap-2 rounded-md px-1 py-0.5 text-left text-xs text-[var(--text-muted)] transition-shadow hover:text-[var(--text-primary)] {flash}"
							title="Read the summary the conversation continued from"
						>
							{@render compactionLine(notice)}
						</button>
					{:else}
						<div
							data-at={notice.timestamp}
							class="mt-3 flex min-w-0 items-center gap-2 rounded-md px-1 py-0.5 text-xs text-[var(--text-muted)] transition-shadow {flash}"
						>
							{@render compactionLine(notice)}
						</div>
					{/if}
				{:else}
					<button
						type="button"
						onclick={() => (dialogEventId = notice.id)}
						data-at={notice.timestamp}
						class="mt-3 flex w-full items-start gap-2 rounded-md border border-[var(--error)]/40 bg-[var(--error-subtle)] px-3 py-2 text-left text-sm text-[var(--error)] transition-shadow {flashAt ===
						notice.timestamp
							? 'ring-2 ring-[var(--accent)]'
							: ''}"
					>
						<AlertTriangle class="mt-0.5 h-4 w-4 shrink-0" />
						<span class="min-w-0">
							<span class="font-medium">{getDisplayTitle(notice)}</span>
							{#if getDisplaySummary(notice) && getDisplaySummary(notice) !== getDisplayTitle(notice)}
								<span class="block text-xs opacity-80"
									>{getDisplaySummary(notice)}</span
								>
							{/if}
						</span>
					</button>
				{/if}
			{/each}

			{#if turn.answer}
				<div class="mt-4">
					{@render speaker('Claude', turn.answer)}
					{@render clamped(
						turn.answer,
						isLong(turn.answer, 1600, 18),
						'max-h-[24rem]',
						'Show the whole answer'
					)}
				</div>
			{:else if turn.prompt && isLive && isLastTurn(turn)}
				<div class="mt-4 flex items-center gap-2 text-xs text-[var(--text-muted)]">
					<Loader2 class="h-3.5 w-3.5 animate-spin" />
					Claude is working…
				</div>
			{:else if turn.prompt}
				<p class="mt-3 text-xs italic text-[var(--text-muted)]">No answer in this turn.</p>
			{/if}

			{#if turn.trailing.length}
				{@render stepsLine(
					`${turn.id}:trailing`,
					'Then',
					turn.trailing,
					span(turn.answer?.timestamp, turn.trailing[turn.trailing.length - 1].timestamp)
				)}
			{/if}
		</article>
	{/each}
</div>

{#if dialogEvent}
	<Modal
		open={true}
		onOpenChange={(open) => {
			if (!open) dialogEventId = null;
		}}
		title={getDisplayTitle(dialogEvent)}
		description={formatDate(dialogEvent.timestamp)}
		maxWidth="xl"
		anchor="top"
	>
		{#snippet headerActions()}
			<button
				onclick={() => (dialogEventId = navigable[dialogIndex - 1]?.id ?? dialogEventId)}
				disabled={dialogIndex <= 0}
				class="rounded-md p-1 text-[var(--text-muted)] transition-colors hover:text-[var(--text-primary)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)] disabled:cursor-not-allowed disabled:opacity-30"
				aria-label="Previous event"
			>
				<ChevronLeft size={20} />
			</button>
			<button
				onclick={() => (dialogEventId = navigable[dialogIndex + 1]?.id ?? dialogEventId)}
				disabled={dialogIndex < 0 || dialogIndex >= navigable.length - 1}
				class="rounded-md p-1 text-[var(--text-muted)] transition-colors hover:text-[var(--text-primary)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)] disabled:cursor-not-allowed disabled:opacity-30"
				aria-label="Next event"
			>
				<ChevronRight size={20} />
			</button>
		{/snippet}
		{#snippet titleSnippet()}
			{#if dialogEvent}
				<EventDetailTitle
					event={dialogEvent}
					{currentAgentId}
					{agentHref}
					{mainSessionHref}
				/>
			{/if}
		{/snippet}
		<div class="max-h-[70vh] overflow-auto break-words">
			<EventDetailBody event={dialogEvent} {projectPath} />
		</div>
	</Modal>
{/if}
