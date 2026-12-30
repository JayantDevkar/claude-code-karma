<script lang="ts">
	import { tick, untrack } from 'svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import { ChevronRight, ChevronLeft, AlertTriangle, Minimize2, Loader2 } from 'lucide-svelte';
	import type { TimelineEvent } from '$lib/api-types';
	import Modal from '$lib/components/ui/Modal.svelte';
	import { formatDate } from '$lib/utils';
	import { buildAgentHref } from '$lib/utils/agent-identity';
	import {
		getDisplayTitle,
		getDisplaySummary,
		getEventBadges,
		isEventExpandable
	} from './timeline-display';
	import ImageAttachments from '$lib/components/ImageAttachments.svelte';
	import EventContent from './EventContent.svelte';
	import EventDetailTitle from './EventDetailTitle.svelte';
	import EventDetailBody from './EventDetailBody.svelte';
	import TurnList from './TurnList.svelte';
	import TurnWork from './TurnWork.svelte';
	import WaitingCard from './WaitingCard.svelte';
	import {
		groupTurns,
		nextShownTurn,
		waitingCalls,
		commandLine,
		promptLine,
		repliesFrom,
		formatClock,
		formatOffset,
		formatSpan,
		type ConversationTurn,
		type WaitingFor
	} from './conversation-turns';

	interface Props {
		events: TimelineEvent[];
		/** Claude is still on the newest turn */
		running?: boolean;
		/** What the session waits on the reader for; null when it does not wait */
		waitingFor?: WaitingFor | null;
		/** Set when the session's terminal can be brought to the front */
		terminalSessionId?: string | null;
		/** The turn on screen; null until the timeline arrives, then the newest */
		shownId?: string | null;
		/** The newest turn when the timeline last changed; kept by the caller with shownId */
		previousNewestId?: string | null;
		currentAgentId?: string | null;
		projectPath?: string | null;
		projectEncoded?: string;
		sessionSlug?: string;
		/** Show the turn with the notice at this time and scroll to it, then call onFocused */
		focusAt?: string | null;
		onFocused?: () => void;
	}

	let {
		events,
		running = false,
		waitingFor = null,
		terminalSessionId = null,
		shownId = $bindable(null),
		previousNewestId = $bindable(null),
		currentAgentId = null,
		projectPath = null,
		projectEncoded,
		sessionSlug,
		focusAt = null,
		onFocused
	}: Props = $props();

	const turns = $derived(groupTurns(events, !currentAgentId));
	const start = $derived(events[0]?.timestamp ?? '');
	const index = $derived.by(() => {
		const at = turns.findIndex((t) => t.id === shownId);
		return at >= 0 ? at : turns.length - 1;
	});
	const turn = $derived<ConversationTurn | undefined>(turns[index]);
	const isNewest = $derived(index === turns.length - 1);
	// Still being worked on; every other turn is finished
	const unfinished = $derived(isNewest && (running || !!waitingFor));
	const waitingId = $derived(waitingFor ? (turns[turns.length - 1]?.id ?? null) : null);

	// Folded step lists the reader opened, and long prompts shown in full
	const openSteps = new SvelteSet<string>();
	const shownInFull = new SvelteSet<string>();

	function toggle(set: SvelteSet<string>, key: string) {
		if (set.has(key)) set.delete(key);
		else set.add(key);
	}

	// Keeps the reader's place as polls replace the events; see nextShownTurn
	$effect.pre(() => {
		const list = turns;
		const current = shownId;
		untrack(() => {
			if (!list.length) return;
			const next = nextShownTurn(
				list,
				current,
				previousNewestId,
				current !== null && openSteps.has(current)
			);
			previousNewestId = list[list.length - 1].id;
			if (next !== current) shownId = next;
		});
	});

	// The first reply put on screen for the shown turn: it stays until another turn is shown
	let anchor = $state<{ turn: string; reply: string | null } | null>(null);
	$effect.pre(() => {
		const t = turn;
		untrack(() => {
			if (t && (anchor?.turn !== t.id || !anchor.reply)) {
				anchor = { turn: t.id, reply: t.answer?.id ?? null };
			}
		});
	});
	const replies = $derived(
		turn ? repliesFrom(turn, anchor?.turn === turn.id ? anchor.reply : null) : []
	);
	// Tool calls after the last reply mean a later, short one may have been left out
	const workedOn = $derived(!unfinished && !!turn?.trailing.some((e) => e.metadata?.tool_id));

	// Said only for what the reader did; a poll never writes here
	let announcement = $state('');
	function announce(id: string) {
		const at = turns.findIndex((t) => t.id === id);
		if (at >= 0) {
			announcement = `Turn ${at + 1} of ${turns.length}: ${promptLine(turns[at])}`;
		}
	}

	let root: HTMLDivElement | undefined = $state();
	let article: HTMLElement | undefined = $state();
	let flashAt = $state<string | null>(null);

	// Never scrolls the page: the list scrolls itself
	function pick(id: string) {
		if (id !== turn?.id) announce(id);
		shownId = id;
	}

	/** For the "Show it" button above this view */
	export function show(id: string) {
		pick(id);
		tick().then(() => article?.focus({ preventScroll: true }));
	}

	// The pager sits under a long answer: start the next turn at its top
	function page(id: string) {
		pick(id);
		tick().then(() => {
			if (article && article.getBoundingClientRect().top < 0) {
				article.scrollIntoView?.({ block: 'start' });
			}
		});
	}

	// Waits for the events too: the Overview can ask before the conversation has loaded
	$effect(() => {
		const at = focusAt;
		if (!at || !root || turns.length === 0) return;
		const target = turns.find((t) => t.notices.some((n) => n.timestamp === at));
		if (!target) return;
		untrack(() => pick(target.id));
		tick().then(() => {
			const el = root?.querySelector<HTMLElement>(`[data-at="${CSS.escape(at)}"]`);
			if (!el) return;
			const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
			el.scrollIntoView?.({ block: 'center', behavior: reduce ? 'auto' : 'smooth' });
			flashAt = at;
			setTimeout(() => (flashAt = flashAt === at ? null : flashAt), 1600);
			onFocused?.();
		});
	});

	function isLongPrompt(event: TimelineEvent): boolean {
		const text =
			commandLine(event) ?? String(event.metadata?.full_content ?? event.summary ?? '');
		return text.length > 700 || text.split('\n').length > 10;
	}

	// How long the turn took, up to the last thing it did
	function took(t: ConversationTurn): string | null {
		const last = t.trailing[t.trailing.length - 1] ?? t.answer ?? t.steps[t.steps.length - 1];
		if (!t.prompt || !last) return null;
		const seconds = (Date.parse(last.timestamp) - Date.parse(t.prompt.timestamp)) / 1000;
		return seconds >= 1 ? formatSpan(seconds) : null;
	}

	function promptHeading(prompt: TimelineEvent): string {
		if (!prompt.metadata?.is_task_prompt) return 'You asked';
		const sender = getEventBadges(prompt, currentAgentId).sender;
		return `Task from ${sender?.label ?? 'main session'}`;
	}

	function promptNote(prompt: TimelineEvent): string | null {
		const source = prompt.metadata?.prompt_source;
		if (source === 'queued') return 'queued';
		return source === 'suggestion_accepted' ? 'accepted suggestion' : null;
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
</script>

{#snippet time(event: TimelineEvent)}
	<time
		datetime={event.timestamp}
		title="{formatDate(event.timestamp)} ({formatOffset(event.timestamp, start)})"
		>{formatClock(event.timestamp, start)}</time
	>
{/snippet}

{#snippet compactionLine(notice: TimelineEvent)}
	<Minimize2 class="h-3.5 w-3.5 shrink-0 text-[var(--nav-orange)]" />
	<span class="shrink-0">{getDisplayTitle(notice)}</span>
	{#if getDisplaySummary(notice)}
		<span class="truncate">· {getDisplaySummary(notice)}</span>
	{/if}
{/snippet}

{#snippet noticeRow(notice: TimelineEvent)}
	{@const flash = flashAt === notice.timestamp ? 'ring-2 ring-[var(--accent)]' : ''}
	{#if notice.event_type === 'compaction'}
		{@const cls = `mt-3 flex w-full min-w-0 items-center gap-2 rounded-md px-1 py-0.5 text-left text-xs text-[var(--text-muted)] transition-shadow ${flash}`}
		{#if isEventExpandable(notice)}
			<button
				type="button"
				onclick={() => (dialogEventId = notice.id)}
				data-at={notice.timestamp}
				class="{cls} hover:text-[var(--text-primary)]"
				title="Read the summary the conversation continued from"
			>
				{@render compactionLine(notice)}
			</button>
		{:else}
			<div data-at={notice.timestamp} class={cls}>{@render compactionLine(notice)}</div>
		{/if}
	{:else}
		<button
			type="button"
			onclick={() => (dialogEventId = notice.id)}
			data-at={notice.timestamp}
			class="mt-3 flex w-full items-start gap-2 rounded-md border border-[var(--error)]/40 bg-[var(--error-subtle)] px-3 py-2 text-left text-sm text-[var(--error)] transition-shadow {flash}"
		>
			<AlertTriangle class="mt-0.5 h-4 w-4 shrink-0" />
			<span class="min-w-0 [overflow-wrap:anywhere]">
				<span class="font-medium">{getDisplayTitle(notice)}</span>
				{#if getDisplaySummary(notice) && getDisplaySummary(notice) !== getDisplayTitle(notice)}
					<span class="block text-xs">{getDisplaySummary(notice)}</span>
				{/if}
			</span>
		</button>
	{/if}
{/snippet}

<div class="turns" data-conversation bind:this={root}>
	<p class="sr-only" aria-live="polite" data-announce>{announcement}</p>
	{#if turn}
		<div class="columns">
			<TurnList {turns} shownId={turn.id} {waitingId} {start} onPick={pick} />

			<article class="read" data-turn-id={turn.id} tabindex="-1" bind:this={article}>
				{#if turn.prompt}
					{@const prompt = turn.prompt}
					{@const long = isLongPrompt(prompt)}
					{@const full = shownInFull.has(prompt.id)}
					{@const command = commandLine(prompt)}
					<div class="asked turn-md">
						<div class="label">
							<h3>{promptHeading(prompt)}</h3>
							{@render time(prompt)}
							{#if promptNote(prompt)}<span>{promptNote(prompt)}</span>{/if}
						</div>
						<div class:folded={long && !full}>
							{#if command === null}
								<EventContent event={prompt} plain />
							{:else}
								{#if prompt.metadata?.image_attachments?.length}
									<ImageAttachments
										attachments={prompt.metadata.image_attachments}
									/>
								{/if}
								<p class="command">{command}</p>
							{/if}
						</div>
						{#if long}
							<button
								type="button"
								class="more"
								onclick={() => toggle(shownInFull, prompt.id)}
							>
								{full ? 'Show less' : 'Show the whole prompt'}
							</button>
						{/if}
						{#if command !== null && (prompt.metadata?.skill_body || prompt.metadata?.result_content)}
							<button
								type="button"
								class="more block"
								onclick={() => (dialogEventId = prompt.id)}
							>
								{prompt.metadata.skill_body
									? 'Show the skill instructions'
									: 'Show the output'}
							</button>
						{/if}
					</div>
				{:else}
					<div class="label"><h3>Before the first prompt</h3></div>
				{/if}

				{#if waitingFor && isNewest}
					{#key turn.id}
						<WaitingCard
							{waitingFor}
							calls={waitingCalls(turn, waitingFor)}
							{terminalSessionId}
						/>
					{/key}
				{/if}

				{#each turn.notices as notice (notice.id)}
					{@render noticeRow(notice)}
				{/each}

				<div class="body">
					<div class="min-w-0">
						{#if replies.length}
							<div class="label">
								<h3>{workedOn ? "Claude's last long reply" : 'Claude answered'}</h3>
								{@render time(replies[0])}
							</div>
							{#each replies as reply, i (reply.id)}
								{#if i}<div class="label later">
										Then, {@render time(reply)}
									</div>{/if}
								<div class="answer turn-md">
									<EventContent event={reply} plain />
								</div>
							{/each}
						{:else if waitingFor && isNewest}
							<div class="label"><h3>No answer yet</h3></div>
							<p class="quiet">Claude stopped to ask you something first.</p>
						{:else if unfinished}
							<p class="quiet flex items-center gap-2">
								<Loader2
									class="h-3.5 w-3.5 animate-spin motion-reduce:animate-none"
								/>
								Claude is working…
							</p>
						{:else}
							<p class="quiet">
								No answer to show. Karma leaves out replies of 50 characters or
								fewer.
							</p>
						{/if}
					</div>
					<TurnWork
						{turn}
						took={took(turn)}
						{start}
						open={openSteps.has(turn.id)}
						onToggle={() => toggle(openSteps, turn.id)}
						onOpen={(id) => (dialogEventId = id)}
						{agentHref}
					/>
				</div>

				<div class="pager">
					<!-- aria-disabled, not disabled: a disabled button would drop keyboard focus -->
					<button
						type="button"
						aria-disabled={index === 0}
						onclick={() => index > 0 && page(turns[index - 1].id)}
						>Previous prompt</button
					>
					<button
						type="button"
						aria-disabled={isNewest}
						onclick={() => !isNewest && page(turns[index + 1].id)}>Next prompt</button
					>
				</div>
			</article>
		</div>
	{/if}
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

<style>
	.turns {
		container: turns / inline-size;
	}

	.columns {
		display: grid;
		grid-template-columns: 290px minmax(0, 1fr);
		gap: 32px;
		align-items: start;
	}

	.read {
		min-width: 0;
		padding-left: 32px;
		border-left: 1px solid var(--border);
		scroll-margin-top: 72px;
	}

	.label {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		gap: 0 8px;
		margin-bottom: 4px;
		font-size: 13px;
		font-variant-numeric: tabular-nums;
		color: var(--text-secondary);
	}

	.label h3 {
		font-weight: 600;
		color: var(--text-primary);
	}

	.asked {
		padding: 14px 18px;
		background: var(--accent-subtle);
		border-radius: var(--radius-lg);
		overflow-wrap: anywhere;
	}

	.folded {
		max-height: 9rem;
		overflow: hidden;
		mask-image: linear-gradient(to bottom, #000 60%, transparent);
	}

	.more {
		min-height: 28px;
		font-size: 13px;
		font-weight: 500;
		color: var(--accent);
		cursor: pointer;
	}

	.more:hover {
		text-decoration: underline;
	}

	.body {
		display: grid;
		grid-template-columns: minmax(0, 1fr) 220px;
		gap: 32px;
		margin-top: 20px;
	}

	.command {
		max-width: 68ch;
		font-size: 16px;
		font-weight: 500;
		white-space: pre-wrap;
	}

	.later {
		margin-top: 20px;
	}

	.quiet {
		font-size: 14px;
		color: var(--text-secondary);
	}

	.pager {
		display: flex;
		justify-content: space-between;
		gap: 12px;
		margin-top: 28px;
		padding-top: 16px;
		border-top: 1px solid var(--border);
	}

	.pager button {
		min-height: 36px;
		padding: 0 12px;
		font-size: 13px;
		font-weight: 500;
		border: 1px solid var(--border);
		border-radius: var(--radius-md);
		cursor: pointer;
	}

	.pager button:hover {
		background: var(--bg-muted);
	}

	.pager button[aria-disabled='true'] {
		opacity: 0.4;
		cursor: default;
	}

	/* The prompt: larger and heavier than the answer */
	.asked :global(.markdown-preview) {
		max-width: 68ch;
		font-size: 16px;
		font-weight: 500;
		line-height: 1.5;
	}

	.asked :global(:is(p, li, ul, ol, blockquote)) {
		color: var(--text-primary);
		line-height: 1.5;
	}

	/* Muted text is under 4.5:1 on the tint */
	.asked :global(.text-\[var\(--text-muted\)\]:not(button)) {
		color: var(--text-secondary);
	}

	.answer :global(.markdown-preview) {
		font-size: 15px;
		line-height: 1.65;
	}

	.answer :global(:is(p, li, ul, ol)) {
		max-width: 68ch;
		color: var(--text-primary);
		line-height: 1.65;
	}

	/* A heading inside a message never outranks the turn */
	.turns :global(.turn-md .markdown-preview :is(h1, h2, h3, h4, h5, h6)) {
		margin: 20px 0 4px;
		padding: 0;
		border: 0;
		font-size: 15px;
		font-weight: 600;
		line-height: 1.5;
		letter-spacing: 0;
		text-wrap: balance;
	}

	.turns :global(.turn-md .markdown-preview > :first-child) {
		margin-top: 0;
	}

	.turns :global(.turn-md .markdown-preview > :last-child) {
		margin-bottom: 0;
	}

	@container turns (max-width: 900px) {
		.columns {
			grid-template-columns: minmax(0, 1fr);
			gap: 16px;
		}

		.read {
			padding-left: 0;
			border-left: 0;
		}
	}

	@container turns (max-width: 680px) {
		.body {
			grid-template-columns: minmax(0, 1fr);
			gap: 20px;
		}

		/* 16px to read, nothing under 14px; the prompt stays the larger of the two */
		.label,
		.more,
		.pager button {
			font-size: 14px;
		}

		.command,
		.asked :global(.markdown-preview) {
			font-size: 17px;
		}

		/* Small text of the shared components, and the copy button's tooltip */
		.turns :global(.text-xs),
		.turns :global([class*='text-[1']),
		.turns :global(.md-global-copy::before) {
			font-size: 14px;
		}

		/* 44px targets; code copy buttons already have that touch area */
		.turns :global(button:not(.md-copy-btn)),
		.turns :global(a.item) {
			min-height: 44px;
		}

		.turns :global(.md-global-copy) {
			min-width: 44px;
		}

		.pager button {
			min-height: 44px;
		}

		.answer :global(.markdown-preview),
		.turns :global(.turn-md .markdown-preview :is(h1, h2, h3, h4, h5, h6)) {
			font-size: 16px;
		}
	}
</style>
