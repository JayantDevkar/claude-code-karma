<script lang="ts">
	import { tick, untrack } from 'svelte';
	import { SvelteMap, SvelteSet } from 'svelte/reactivity';
	import {
		AlertTriangle,
		Check,
		ChevronLeft,
		ChevronRight,
		Copy,
		Minimize2
	} from 'lucide-svelte';
	import type { TimelineEvent } from '$lib/api-types';
	import Modal from '$lib/components/ui/Modal.svelte';
	import ImageAttachments from '$lib/components/ImageAttachments.svelte';
	import { copyToClipboard, formatDate } from '$lib/utils';
	import EventContent from './EventContent.svelte';
	import EventDetailBody from './EventDetailBody.svelte';
	import EventDetailTitle from './EventDetailTitle.svelte';
	import PromptStrip from './PromptStrip.svelte';
	import TurnWork from './TurnWork.svelte';
	import WaitingCard from './WaitingCard.svelte';
	import WorkingLine from './WorkingLine.svelte';
	import {
		buildAgentHref,
		getDisplaySummary,
		getDisplayTitle,
		getEventBadges,
		isEventExpandable
	} from './timeline-display';
	import {
		commandLine,
		formatClock,
		formatOffset,
		formatSpan,
		groupTurns,
		isEmptyReply,
		isInterruption,
		lastWork,
		latestReply,
		promptLine,
		promptRows,
		shownReplies,
		stepsOf,
		waitingCalls,
		type ConversationTurn,
		type Place,
		type TurnPart,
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
		/**
		 * Where the reader is; null at the default place, the newest turn. Read once, when the
		 * timeline first arrives, and written after scrolling settles.
		 */
		place?: Place | null;
		/** Ids of the notices put on screen; the caller keeps them for as long as the page is open */
		shownNotices?: Set<string>;
		currentAgentId?: string | null;
		projectPath?: string | null;
		projectEncoded?: string;
		sessionSlug?: string;
		/** Scroll to the notice at this time, then call onFocused */
		focusAt?: string | null;
		onFocused?: () => void;
	}

	let {
		events,
		running = false,
		waitingFor = null,
		terminalSessionId = null,
		place = $bindable(null),
		shownNotices = new Set<string>(),
		currentAgentId = null,
		projectPath = null,
		projectEncoded,
		sessionSlug,
		focusAt = null,
		onFocused
	}: Props = $props();

	// Where a turn lands when its scroll margin, below the pinned bars, cannot be read
	const TOP = 68;

	const noticesOf = (turn: ConversationTurn) => turn.parts.flatMap((part) => part.notices);
	// A notice once shown stays, though a later reply marks its error healed
	const turns = $derived.by(() => {
		const grouped = groupTurns(events, !currentAgentId, shownNotices);
		for (const n of grouped.flatMap(noticesOf)) shownNotices.add(n.id);
		return grouped;
	});
	const start = $derived(events[0]?.timestamp ?? '');
	const newestId = $derived(turns[turns.length - 1]?.id ?? null);
	const working = $derived(running && !waitingFor);
	const rows = $derived(
		promptRows(turns, waitingFor ? newestId : null, start, working ? newestId : null)
	);

	// The newest reply when a turn was first drawn stays, and later ones are added below it
	const firstShown = new Map<string, string>();
	function replies(turn: ConversationTurn): TimelineEvent[][] {
		const latest = latestReply(turn);
		if (latest && !firstShown.has(turn.id)) {
			// After a reload, from the reply the saved offset was measured with
			const kept = untrack(() => (place?.id === turn.id ? place.from : undefined));
			firstShown.set(turn.id, kept ?? latest.id);
		}
		return shownReplies(turn, firstShown.get(turn.id) ?? null);
	}

	// Folded steps the reader opened (true: opened while unfinished), and prompts shown in full
	const openSteps = new SvelteMap<string, boolean>();
	const shownInFull = new SvelteSet<string>();

	function toggleSteps(id: string, unfinished: boolean) {
		if (openSteps.has(id)) openSteps.delete(id);
		else openSteps.set(id, unfinished);
	}

	let root: HTMLDivElement | undefined = $state();
	let flashAt = $state<string | null>(null);

	let readingId = $state<string | null>(null);
	// A jump holds its turn until the reader moves: a short last turn never reaches the top
	let pinned: string | null = null;
	let pinnedY = 0;
	let placed = false;
	let last: Place | null = null;
	let frame = 0;
	let reading = 0;
	let settle: ReturnType<typeof setTimeout> | undefined;

	const hidden = () => !root || !!root.closest('[hidden]');
	const article = (id: string | null) =>
		id ? root?.querySelector<HTMLElement>(`[data-turn-id="${CSS.escape(id)}"]`) : null;
	const marginOf = (el: HTMLElement) => parseFloat(getComputedStyle(el).scrollMarginTop) || TOP;

	// Turns off screen have only an estimated height, so a far landing is corrected until it holds
	function land(find: () => HTMLElement | null | undefined, offset = 0, center = false) {
		cancelAnimationFrame(frame);
		let tries = 0;
		let still = 0;
		const step = () => {
			const el = find();
			if (!el || hidden()) return;
			const box = el.getBoundingClientRect();
			const want = center ? (window.innerHeight - box.height) / 2 : marginOf(el) - offset;
			const off = box.top - want;
			if (Math.abs(off) > 1) {
				window.scrollBy({ top: off, behavior: 'instant' });
				still = 0;
			} else still++;
			pinnedY = window.scrollY;
			if (++tries < 12 && still < 3) frame = requestAnimationFrame(step);
		};
		step();
	}

	// The reader has taken over
	function release() {
		pinned = null;
		cancelAnimationFrame(frame);
	}

	const atEnd = () =>
		window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 60;

	function read() {
		reading = 0;
		if (!placed || hidden()) return;
		const all = root!.querySelectorAll<HTMLElement>('[data-turn-id]');
		if (!all.length) return;
		// Dragging the scrollbar fires no other event
		if (Math.abs(window.scrollY - pinnedY) > 4) pinned = null;
		const line = marginOf(all[0]) + 52;
		let at = 0;
		let low = 0;
		let high = all.length - 1;
		while (low <= high) {
			const mid = (low + high) >> 1;
			if (all[mid].getBoundingClientRect().top <= line) {
				at = mid;
				low = mid + 1;
			} else high = mid - 1;
		}
		if (atEnd()) at = all.length - 1;
		readingId = pinned ?? all[at].dataset.turnId!;
		save();
	}

	// Once scrolling settles, never per frame: the caller writes this into the URL
	function save() {
		clearTimeout(settle);
		settle = setTimeout(() => {
			const el = article(readingId);
			if (!el || hidden()) return;
			const offset = Math.round(marginOf(el) - el.getBoundingClientRect().top);
			last = { id: readingId!, offset, from: firstShown.get(readingId!) };
			const usual = readingId === newestId && Math.abs(offset) < 40;
			place = usual ? null : last;
		}, 250);
	}

	function onScroll() {
		reading ||= requestAnimationFrame(read);
	}

	$effect(() => () => {
		cancelAnimationFrame(frame);
		cancelAnimationFrame(reading);
		clearTimeout(settle);
	});

	// Opens where the caller says, else at the newest turn, before the first paint
	$effect(() => {
		if (placed || !root || !turns.length) return;
		untrack(() => {
			placed = true;
			const from = place && turns.some((t) => t.id === place!.id) ? place : null;
			last = from;
			readingId = from?.id ?? newestId;
			pinned = readingId;
			tick().then(() => {
				if (!focusAt) land(() => article(readingId), from?.offset ?? 0);
			});
		});
	});

	// A new turn moves nothing, but a reader who was at the end is no longer at the default place
	$effect(() => {
		void newestId;
		untrack(() => {
			if (placed) save();
		});
	});

	// Other tabs share the page's scroll: come back to the same spot when shown again
	$effect(() => {
		if (!root || typeof ResizeObserver === 'undefined') return;
		let height: number | null = null;
		const observer = new ResizeObserver(([entry]) => {
			const now = entry.contentRect.height;
			// Also the first box of a page whose timeline arrived behind another tab.
			// A jump made while the tab was hidden keeps its own target
			if (!height && now && !pinned) {
				land(() => article(last?.id ?? newestId), last?.offset ?? 0);
			}
			height = now;
		});
		observer.observe(root);
		return () => observer.disconnect();
	});

	// Said only for what the reader did; a poll never writes here
	let announcement = $state('');

	/** into: the keyboard moves into the turn, so Tab carries on from there */
	function go(id: string, into = false) {
		const at = turns.findIndex((t) => t.id === id);
		if (at < 0) return;
		announcement = `Turn ${at + 1} of ${turns.length}: ${promptLine(turns[at])}`;
		readingId = pinned = id;
		last = { id, offset: 0 };
		land(() => article(id));
		if (into) article(id)?.focus({ preventScroll: true });
		save();
	}

	// Waits for the events too: the Overview can ask before the conversation has loaded
	$effect(() => {
		const at = focusAt;
		if (!at || !root || turns.length === 0) return;
		const target = turns.find((t) => noticesOf(t).some((n) => n.timestamp === at));
		if (!target) return;
		untrack(() => go(target.id));
		tick().then(() => {
			const find = () => root?.querySelector<HTMLElement>(`[data-at="${CSS.escape(at)}"]`);
			if (!find()) return;
			land(find, 0, true);
			flashAt = at;
			setTimeout(() => (flashAt = flashAt === at ? null : flashAt), 1600);
			onFocused?.();
		});
	});

	function promptText(prompt: TimelineEvent): string {
		return commandLine(prompt) ?? String(prompt.metadata?.full_content ?? prompt.summary ?? '');
	}

	const isLong = (text: string) => text.length > 180 || text.split('\n').length > 3;

	let copied = $state<string | null>(null);
	async function copyPrompt(prompt: TimelineEvent) {
		await copyToClipboard(promptText(prompt));
		copied = prompt.id;
		setTimeout(() => (copied = copied === prompt.id ? null : copied), 2000);
	}

	// How long a part took, up to the last thing Claude did in it
	function took(part: TurnPart, from: TimelineEvent | null | undefined): string | null {
		const end = lastWork(part);
		if (!from || !end) return null;
		const seconds = (Date.parse(end.timestamp) - Date.parse(from.timestamp)) / 1000;
		return seconds >= 1 ? formatSpan(seconds) : null;
	}

	// A background task's own summary is already a sentence: 'Agent "Audit" finished'
	function wakeLine(event: TimelineEvent): string {
		const own = ['task_notification', 'shell_command'].includes(event.event_type);
		return (own && getDisplaySummary(event)) || getDisplayTitle(event);
	}

	const usesTool = (e: TimelineEvent) => !!e.metadata?.tool_id;

	function promptNote(prompt: TimelineEvent): string | null {
		if (prompt.metadata?.is_task_prompt) {
			const sender = getEventBadges(prompt, currentAgentId).sender;
			return `Task from ${sender?.label ?? 'main session'}`;
		}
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

<svelte:window
	onscroll={onScroll}
	onwheelcapture={release}
	ontouchstartcapture={release}
	onkeydowncapture={release}
	onpointerdowncapture={release}
/>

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
		<!-- The API cuts a long message to make the title, so the title is often its start -->
		{@const title = getDisplayTitle(notice)}
		{@const summary = getDisplaySummary(notice) ?? ''}
		<button
			type="button"
			onclick={() => (dialogEventId = notice.id)}
			data-at={notice.timestamp}
			class="mt-3 flex w-full items-start gap-2 rounded-md border border-[var(--error)]/40 bg-[var(--error-subtle)] px-3 py-2 text-left text-sm text-[var(--error)] transition-shadow {flash}"
		>
			<AlertTriangle class="mt-0.5 h-4 w-4 shrink-0" />
			<span class="min-w-0 [overflow-wrap:anywhere]">
				{#if title && !summary.startsWith(title)}
					<span class="font-medium">{title}</span>
					{#if summary}<span class="block text-xs">{summary}</span>{/if}
				{:else}
					<span class="font-medium">{summary}</span>
				{/if}
			</span>
		</button>
	{/if}
{/snippet}

<div class="turns" data-conversation bind:this={root}>
	<p class="sr-only" aria-live="polite" data-announce>{announcement}</p>
	{#if turns.length}
		<div class="columns">
			<PromptStrip
				{rows}
				readingId={readingId ?? newestId!}
				onGo={go}
				onEnter={(id) => article(id)?.focus({ preventScroll: true })}
			/>

			<div class="read">
				{#each turns as turn, i (turn.id)}
					{@const newest = turn.id === newestId}
					{@const unfinished = newest && (running || !!waitingFor)}
					{@const shown = replies(turn)}
					<article
						class="turn"
						data-turn-id={turn.id}
						tabindex="-1"
						aria-label="Turn {i + 1}: {rows[i].text}"
					>
						{#if turn.prompt}
							{@const prompt = turn.prompt}
							{@const text = promptText(prompt)}
							{@const long = isLong(text)}
							{@const full = shownInFull.has(prompt.id)}
							{@const command = commandLine(prompt)}
							<div class="you">
								<div class="bubble">
									<span class="sr-only">You asked:</span>
									{#if prompt.metadata?.image_attachments?.length}
										<ImageAttachments
											attachments={prompt.metadata.image_attachments}
										/>
									{/if}
									<p class="text" class:cut={long && !full}>{text}</p>
									{#if long}
										<button
											type="button"
											class="more"
											aria-expanded={full}
											onclick={() =>
												full
													? shownInFull.delete(prompt.id)
													: shownInFull.add(prompt.id)}
										>
											{full ? 'Show less' : 'Show all'}
										</button>
									{/if}
									{#if command !== null && (prompt.metadata?.skill_body || prompt.metadata?.result_content)}
										<button
											type="button"
											class="more"
											onclick={() => (dialogEventId = prompt.id)}
										>
											{prompt.metadata.skill_body
												? 'Show the skill instructions'
												: 'Show the output'}
										</button>
									{/if}
								</div>
							</div>
							<p class="when">
								<button
									type="button"
									class="copy"
									aria-label={copied === prompt.id ? 'Copied' : 'Copy prompt'}
									onclick={() => copyPrompt(prompt)}
								>
									{#if copied === prompt.id}<Check size={13} />{:else}<Copy
											size={13}
										/>{/if}
								</button>
								{#if promptNote(prompt)}<span>{promptNote(prompt)}</span>{/if}
								{@render time(prompt)}
							</p>
						{:else}
							<p class="quiet">Before the first prompt</p>
						{/if}

						{#each turn.parts as part, p (part.id)}
							{@const last = p === turn.parts.length - 1}
							{@const from = p
								? (part.wokenBy ?? part.steps[0] ?? part.answer)
								: turn.prompt}
							{@const open = unfinished && last}
							{@const stopped = stepsOf([part]).some(isInterruption)}
							<div class="part">
								{#if p && from}
									<p class="quiet woken">
										{#if part.wokenBy}
											{@const woke = part.wokenBy}
											<button
												type="button"
												title={wakeLine(woke)}
												onclick={() => (dialogEventId = woke.id)}
											>
												<span>{wakeLine(woke)}</span>
											</button>
										{:else}
											<span>Then</span>
										{/if}
										{@render time(from)}
									</p>
								{/if}

								<TurnWork
									{part}
									took={took(part, from)}
									{start}
									unfinished={open}
									open={openSteps.has(part.id)}
									boxed={openSteps.get(part.id) ?? false}
									onToggle={() => toggleSteps(part.id, open)}
									onOpen={(id) => (dialogEventId = id)}
									{agentHref}
								/>

								{#each shown[p] as reply, r (reply.id)}
									{#if r}<p class="quiet later">
											Then, {@render time(reply)}
										</p>{/if}
									<div class="answer turn-md">
										<span class="sr-only">Claude answered:</span>
										<EventContent event={reply} plain />
									</div>
								{:else}
									{#if p === 0 && waitingFor && newest}
										<p class="quiet">
											Claude stopped to ask you something first.
										</p>
									{:else if turn.prompt && last && !unfinished && stopped}
										<p class="quiet">You interrupted Claude.</p>
									{:else if turn.prompt && p === 0 && !unfinished}
										<p class="quiet">No closing answer from Claude.</p>
									{:else if last && !unfinished && !isEmptyReply(part.answer) && part.steps.some(usesTool)}
										<p class="quiet">
											Claude worked on, with no closing answer.
										</p>
									{/if}
								{/each}
								{#if shown[p].length && !open && part.trailing.some(usesTool)}
									<p class="quiet later">
										{stopped
											? 'You interrupted Claude.'
											: 'Claude worked on after this reply, with no closing answer.'}
									</p>
								{/if}

								<!-- Below the replies: what arrives late never pushes the text down -->
								{#each part.notices as notice (notice.id)}
									{@render noticeRow(notice)}
								{/each}
							</div>
						{/each}
						{#if waitingFor && newest}
							<WaitingCard
								{waitingFor}
								calls={waitingCalls(turn, waitingFor)}
								{terminalSessionId}
							/>
						{/if}
					</article>
				{/each}
				<!-- Always takes its line, so the page keeps its height when the work ends -->
				<div class="now">
					{#if working}<WorkingLine />{/if}
				</div>
			</div>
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
		grid-template-columns: 36px minmax(0, 1fr);
		gap: 0 28px;
	}

	.read {
		min-width: 0;
		padding: 4px 0 40px;
	}

	/* Off-screen turns are not laid out, but stay in the page for browser find and jumps */
	.turn {
		max-width: 900px;
		margin-inline: auto;
		padding: 0 4px;
		scroll-margin-top: calc(var(--pinned, 56px) + 12px);
		content-visibility: auto;
		contain-intrinsic-size: auto 500px;
	}

	.turn:focus-visible {
		outline: 2px solid var(--accent);
		outline-offset: 2px;
	}

	.turn + .turn {
		margin-top: 36px;
	}

	.you {
		display: flex;
		justify-content: flex-end;
	}

	.bubble {
		min-width: 0;
		max-width: 76%;
		padding: 9px 14px;
		font-size: 15px;
		line-height: 1.5;
		color: var(--text-primary);
		background: var(--bg-muted);
		border-radius: var(--radius-lg) var(--radius-lg) var(--radius-xs) var(--radius-lg);
		overflow-wrap: anywhere;
	}

	.text {
		white-space: pre-wrap;
	}

	.cut {
		display: -webkit-box;
		-webkit-box-orient: vertical;
		-webkit-line-clamp: 3;
		line-clamp: 3;
		overflow: hidden;
	}

	.more {
		display: block;
		min-height: 24px;
		font-size: 13px;
		font-weight: 500;
		color: var(--accent);
		cursor: pointer;
	}

	.more:hover {
		text-decoration: underline;
	}

	.when {
		display: flex;
		justify-content: flex-end;
		align-items: center;
		gap: 8px;
		margin-top: 3px;
		font-size: 13px;
		font-variant-numeric: tabular-nums;
		color: var(--text-muted);
	}

	.copy {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		min-width: 24px;
		min-height: 24px;
		border-radius: var(--radius-sm);
		cursor: pointer;
	}

	.now {
		max-width: 900px;
		min-height: 24px;
		margin: 20px auto 0;
		padding: 0 4px;
	}

	.quiet {
		font-size: 14px;
		color: var(--text-secondary);
	}

	.later {
		margin-top: 16px;
	}

	/* Closer than two turns are, so the parts still read as one prompt's */
	.part + .part {
		margin-top: 24px;
	}

	.woken {
		display: flex;
		align-items: center;
		gap: 10px;
		min-height: 24px;
	}

	.woken button {
		min-width: 0;
		overflow: hidden;
		text-align: left;
		text-overflow: ellipsis;
		white-space: nowrap;
		cursor: pointer;
	}

	.woken button:hover {
		color: var(--text-primary);
		text-decoration: underline;
	}

	.woken time {
		flex-shrink: 0;
		font-size: 13px;
		font-variant-numeric: tabular-nums;
		color: var(--text-muted);
	}

	/* The copy button sits under its answer, where it covers no text */
	.answer > :global(div) {
		display: flex;
		flex-direction: column;
	}

	.answer :global(.md-global-copy) {
		order: 9;
		align-self: flex-start;
		margin: 6px 0 0;
	}

	/* Shown on hover and keyboard focus; always on touch */
	@media (hover: hover) {
		.copy,
		.answer :global(.md-global-copy) {
			opacity: 0;
		}

		.turn:hover .copy,
		.turn:hover .answer :global(.md-global-copy),
		.copy:focus-visible,
		.answer :global(.md-global-copy:focus-visible) {
			opacity: 1;
		}
	}

	.answer :global(.markdown-preview) {
		font-size: 16px;
		line-height: 1.65;
		overflow-wrap: anywhere;
	}

	.answer :global(:is(p, li, ul, ol, blockquote)) {
		max-width: 780px;
		color: var(--text-primary);
		line-height: 1.65;
	}

	.answer :global(pre code) {
		font-size: 14px;
	}

	.answer :global(table) {
		display: block;
		overflow-x: auto;
	}

	/* A heading inside a message is never larger than its text */
	.turns :global(.turn-md .markdown-preview :is(h1, h2, h3, h4, h5, h6)) {
		margin: 20px 0 4px;
		padding: 0;
		border: 0;
		font-size: 16px;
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
		/* Not a grid: the picker sticks for the whole conversation, not for its own row */
		.columns {
			display: block;
		}

		/* The sticky picker stands under the pinned bars */
		.turn {
			scroll-margin-top: calc(var(--pinned, 56px) + 68px);
		}
	}

	@container turns (max-width: 680px) {
		.bubble {
			max-width: 92%;
		}

		.when,
		.more {
			font-size: 14px;
		}

		/* Touch has no hover title, so the line gets two rows and the time goes below */
		.woken {
			flex-wrap: wrap;
			gap: 0 10px;
		}

		.woken button {
			width: 100%;
			white-space: normal;
		}

		.woken button span {
			display: -webkit-box;
			-webkit-box-orient: vertical;
			-webkit-line-clamp: 2;
			line-clamp: 2;
			overflow: hidden;
			overflow-wrap: anywhere;
		}

		/* Small text of the shared components, and the copy button's tooltip */
		.turns :global(.text-xs),
		.turns :global([class*='text-[1']),
		.turns :global(.md-global-copy::before) {
			font-size: 14px;
		}

		/* 44px targets; code copy buttons already have that touch area */
		.turns :global(button:not(.md-copy-btn)) {
			min-height: 44px;
		}

		.turns :global(.md-global-copy),
		.copy {
			min-width: 44px;
		}
	}
</style>
