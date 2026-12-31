<script lang="ts">
	import { tick, untrack } from 'svelte';
	import type { PromptRow } from './conversation-turns';

	interface Props {
		rows: PromptRow[];
		/** The prompt the reader is at */
		readingId: string;
		/** into: move the keyboard into the turn as well */
		onGo: (id: string, into?: boolean) => void;
		/** Move the keyboard into the turn without moving the page */
		onEnter?: (id: string) => void;
	}

	let { rows, readingId, onGo, onEnter }: Props = $props();

	// Height of one mark, and the strip's own top padding
	const MARK = 16;
	const PAD = 4;
	const DELAY = 60;

	let rail: HTMLElement | undefined = $state();
	let strip: HTMLElement | undefined = $state();
	let card: HTMLElement | undefined = $state();
	let allButton: HTMLButtonElement | undefined = $state();
	let list: HTMLElement | undefined = $state();

	// The mark being looked at, by id: a poll that replaces the rows leaves it alone
	let lookId = $state<string | null>(null);
	let cardTop = $state(0);
	let over = $state(false);
	let open = $state(false);
	// Which way the list opened; it stays so, though the strip may outgrow its box meanwhile
	let listUp = $state(false);
	let listMax = $state(360);
	let pointerX = 0;
	let pointerY = 0;
	// The keys lead until the pointer really moves: scrolling under a resting one is no pointing
	let byKey = false;
	let timer: ReturnType<typeof setTimeout> | null = null;

	const count = $derived(rows.length);
	const lookAt = $derived(rows.findIndex((r) => r.id === lookId));
	const look = $derived<PromptRow | undefined>(rows[lookAt]);

	function words(row: PromptRow): string {
		const parts = [row.clock, row.text];
		if (row.waiting) parts.push('waiting on you');
		if (row.running) parts.push('still running');
		if (row.endedOnError) parts.push('ended on an error');
		if (row.failed) parts.push(`${row.failed} failed`);
		if (row.files) parts.push(plural(row.files, 'file'));
		return parts.join(', ');
	}

	function plural(n: number, word: string) {
		return `${n} ${n === 1 ? word : `${word}s`}`;
	}

	function markOf(id: string) {
		return strip?.querySelector<HTMLElement>(`[data-mark="${CSS.escape(id)}"]`);
	}

	let missed = false;
	// Moves only the strip, never the page
	function reveal(id: string) {
		const mark = markOf(id);
		if (!strip || !mark) return;
		const box = strip.getBoundingClientRect();
		const at = mark.getBoundingClientRect();
		// No box while the tab is hidden: done when it is shown
		missed = !box.bottom;
		if (missed) return;
		if (at.bottom > box.bottom - 28) strip.scrollTop += at.bottom - box.bottom + 42;
		else if (at.top < box.top + 28) strip.scrollTop -= box.top - at.top + 42;
	}

	// Follows the reader, on a changed prompt only: a strip scrolled by hand stays where it is
	const reading = $derived(readingId);
	$effect(() => {
		const id = reading;
		if (strip) untrack(() => reveal(id));
	});

	function measure() {
		if (strip) over = strip.scrollHeight > strip.clientHeight + 2;
	}
	$effect(() => {
		void count;
		if (strip) tick().then(measure);
	});
	$effect(() => {
		if (!strip || typeof ResizeObserver === 'undefined') return;
		const observer = new ResizeObserver(() => {
			measure();
			// A strip that scrolls gets its scroll box with the next render
			if (missed) tick().then(() => reveal(reading));
		});
		observer.observe(strip);
		return () => observer.disconnect();
	});

	async function show(id: string) {
		lookId = id;
		await tick();
		const mark = markOf(id);
		if (!rail || !card || !mark) return;
		const at = mark.getBoundingClientRect();
		const height = card.offsetHeight;
		// The rail starts where the pinned bars end
		const least = rail.getBoundingClientRect().top;
		const top = Math.min(
			Math.max(at.top + MARK / 2 - height / 2, least),
			window.innerHeight - height - 8
		);
		cardTop = top - least;
	}

	function hide() {
		if (timer) clearTimeout(timer);
		timer = null;
		lookId = null;
	}

	function under(): string | undefined {
		if (!strip) return;
		const y = pointerY - strip.getBoundingClientRect().top - PAD + strip.scrollTop;
		return rows[Math.min(rows.length - 1, Math.max(0, Math.floor(y / MARK)))]?.id;
	}

	// The first look waits a moment; once a card is up it follows at once
	function onPointerMove(e: PointerEvent) {
		if (open || e.pointerType === 'touch') return;
		if (byKey && e.clientX === pointerX && e.clientY === pointerY) return;
		byKey = false;
		pointerX = e.clientX;
		pointerY = e.clientY;
		const id = under();
		if (lookId && id) show(id);
		else if (!timer) {
			timer = setTimeout(() => {
				timer = null;
				const now = under();
				if (now) show(now);
			}, DELAY);
		}
	}

	function go(id: string, into = false) {
		hide();
		open = false;
		onGo(id, into);
	}

	function onClick(e: MouseEvent) {
		pointerY = e.clientY || pointerY;
		const mark = (e.target as HTMLElement).closest<HTMLElement>('[data-mark]');
		const id = mark?.dataset.mark ?? under();
		if (id) go(id);
	}

	function onKeydown(e: KeyboardEvent) {
		if (e.key === 'Escape') return hide();
		const at = lookAt >= 0 ? lookAt : rows.findIndex((r) => r.id === readingId);
		if (e.key === 'Enter') {
			// A second Enter, on the prompt already read, steps into its turn
			if (rows[at]) go(rows[at].id, rows[at].id === readingId);
			return;
		}
		const to = { ArrowUp: at - 1, ArrowDown: at + 1, Home: 0, End: rows.length - 1 }[e.key];
		if (to === undefined) return;
		e.preventDefault();
		const row = rows[to];
		if (!row) return;
		byKey = true;
		reveal(row.id);
		show(row.id);
	}

	async function toggleList() {
		hide();
		open = !open;
		if (!open || !allButton) return;
		listUp = over;
		// Never past the window's lower edge
		const room = listUp
			? allButton.getBoundingClientRect().bottom
			: window.innerHeight - (strip?.getBoundingClientRect().top ?? 0);
		listMax = Math.max(120, Math.min(360, room - 16));
		await tick();
		// Placed once, on opening: a poll never moves the list
		const row = list?.querySelector<HTMLElement>('[aria-current="true"]');
		row?.scrollIntoView?.({ block: 'nearest' });
		row?.focus({ preventScroll: true });
	}

	// After a choice in the picker, Tab carries on in that turn, not in the first one
	let picked = false;
	function onPickerKeydown(e: KeyboardEvent) {
		if (e.key !== 'Tab' || e.shiftKey || !picked || !onEnter) return;
		e.preventDefault();
		picked = false;
		onEnter(readingId);
	}

	function onListKey(e: KeyboardEvent) {
		if (!open) return;
		const buttons = Array.from(list?.querySelectorAll('button') ?? []);
		const at = buttons.indexOf(document.activeElement as HTMLButtonElement);
		const to = { ArrowUp: at - 1, ArrowDown: at + 1, Home: 0, End: buttons.length - 1 }[e.key];
		if (at >= 0 && to !== undefined) {
			e.preventDefault();
			buttons[to]?.focus();
			return;
		}
		if (e.key !== 'Escape') return;
		open = false;
		allButton?.focus({ preventScroll: true });
	}

	function pointerOutside(e: PointerEvent) {
		if (open && !rail?.contains(e.target as Node)) open = false;
	}

	function near(i: number): number | undefined {
		if (lookAt < 0) return;
		const d = Math.abs(i - lookAt);
		return d <= 1 ? d : undefined;
	}
</script>

<svelte:window onkeydown={onListKey} onpointerdown={pointerOutside} onresize={measure} />

{#snippet marks(row: PromptRow)}
	{#if row.waiting}<span class="waiting">Waiting on you</span>{/if}
	{#if row.running}<span class="running">Running</span>{/if}
	{#if row.endedOnError}<span class="failed">Ended on an error</span>{/if}
	{#if row.failed}<span>{row.failed} failed</span>{/if}
	{#if row.files}<span>{plural(row.files, 'file')}</span>{/if}
{/snippet}

<nav class="prompts" aria-label="Prompts">
	<div class="rail" bind:this={rail}>
		<!-- One tab stop: arrows look, Enter goes, Escape closes -->
		<div
			class="strip"
			class:over
			role="listbox"
			tabindex="0"
			aria-label="Prompts: arrow keys to look, Enter to go, Enter again to step in"
			aria-activedescendant="mark-{lookId ?? readingId}"
			bind:this={strip}
			onpointerenter={measure}
			onpointermove={onPointerMove}
			onpointerleave={hide}
			onwheel={() => (byKey = false)}
			onscroll={() => {
				const id = !byKey && strip?.matches(':hover') ? under() : undefined;
				if (lookId && id) show(id);
			}}
			onclick={onClick}
			onkeydown={onKeydown}
			onblur={hide}
		>
			{#each rows as row, i (row.id)}
				<div
					id="mark-{row.id}"
					data-mark={row.id}
					data-near={near(i)}
					class="mark"
					class:failed={row.endedOnError}
					class:waiting={row.waiting}
					class:running={row.running}
					class:reading={row.id === readingId}
					role="option"
					aria-selected={row.id === (lookId ?? readingId)}
					aria-current={row.id === readingId ? 'true' : undefined}
					aria-label={words(row)}
				></div>
			{/each}
		</div>
		<button
			type="button"
			class="all"
			bind:this={allButton}
			aria-expanded={open}
			title="Show all {count} prompts"
			onclick={toggleList}>All</button
		>
		<div
			class="card"
			class:show={!!look}
			style:top="{cardTop}px"
			aria-hidden="true"
			bind:this={card}
		>
			{#if look}
				<p>{look.text}</p>
				<small><span>{look.clock}</span>{@render marks(look)}</small>
			{/if}
		</div>
		{#if open}
			<ol class="list" class:up={listUp} style:max-height="{listMax}px" bind:this={list}>
				{#each rows as row, i (row.id)}
					{#if row.day !== rows[i - 1]?.day}<li class="day">{row.day}</li>{/if}
					<li>
						<button
							type="button"
							data-row={row.id}
							title={row.text}
							aria-current={row.id === readingId ? 'true' : undefined}
							onclick={(e) => go(row.id, e.detail === 0)}
						>
							<span class="q">{row.text}</span>
							<small>{@render marks(row)}</small>
						</button>
					</li>
				{/each}
			</ol>
		{/if}
	</div>
	<select
		class="picker"
		aria-label="Prompt"
		value={readingId}
		onchange={(e) => {
			picked = true;
			onGo(e.currentTarget.value);
		}}
		onkeydown={onPickerKeydown}
	>
		{#each rows as row (row.id)}
			<option value={row.id}
				>{row.clock}{row.waiting
					? ' (waiting on you)'
					: row.running
						? ' (running)'
						: row.endedOnError
							? ' (ended on an error)'
							: ''}
				{row.text}</option
			>
		{/each}
	</select>
</nav>

<style>
	.prompts {
		/* Below the top bar (56px), and the tab bar where there is one */
		position: sticky;
		top: var(--pinned, 56px);
		align-self: start;
		z-index: 6;
		min-width: 0;
	}

	.rail {
		position: relative;
		width: 44px;
		margin-left: -8px;
		padding-top: 16px;
	}

	.strip {
		width: 44px;
		max-height: min(60vh, 520px);
		padding: 4px 0;
		overflow: hidden;
		scrollbar-width: none;
		cursor: pointer;
		border-radius: var(--radius-md);
	}

	/* A short strip is no scroll box, so the wheel over it scrolls the page */
	.strip.over {
		overflow-y: auto;
		overscroll-behavior: contain;
		mask-image: linear-gradient(
			to bottom,
			transparent,
			#000 24px,
			#000 calc(100% - 24px),
			transparent
		);
	}

	.strip:focus-visible {
		outline: 2px solid var(--accent);
		outline-offset: -2px;
		mask-image: none;
	}

	.mark {
		display: flex;
		align-items: center;
		height: 16px;
		padding-left: 8px;
		border-radius: var(--radius-md);
	}

	/* Thick enough to tell a colour by: at 2px red, green and grey look alike */
	.mark::before {
		content: '';
		width: 18px;
		height: 4px;
		border-radius: 3px;
		/* 3:1 on the page in both themes; --text-faint is not */
		background: var(--text-muted);
		transition:
			width var(--duration-fast),
			background-color var(--duration-fast);
	}

	/* Pointing only lengthens a mark; the ground is where the reader is, and no other */
	.mark[data-near='1']::before {
		width: 21px;
	}

	.mark[data-near='0']::before {
		width: 25px;
		background: var(--text-secondary);
	}

	/* A state is larger as well as coloured, so it shows without the colour too */
	.mark:is(.failed, .running, .waiting, .reading)::before {
		width: 28px;
		height: 7px;
	}

	.mark.reading {
		background: var(--bg-muted);
		box-shadow: inset 0 0 0 1px var(--border-hover);
	}

	.mark.reading::before {
		background: var(--text-primary);
	}

	.mark.failed::before {
		background: var(--error);
	}

	.mark.running::before {
		background: var(--success);
	}

	.mark.waiting::before {
		background: var(--info);
	}

	.all {
		min-height: 28px;
		margin: 6px 0 0 4px;
		padding: 0 5px;
		border-radius: var(--radius-md);
		font-size: 13px;
		color: var(--text-muted);
		cursor: pointer;
	}

	.all:hover,
	.all[aria-expanded='true'] {
		color: var(--text-primary);
		background: var(--bg-muted);
	}

	.card,
	.list {
		position: absolute;
		left: 46px;
		width: 300px;
		background: var(--bg-base);
		border: 1px solid var(--border-hover);
		border-radius: var(--radius-lg);
		box-shadow: var(--shadow-elevated);
	}

	.card {
		padding: 9px 12px;
		pointer-events: none;
		visibility: hidden;
		opacity: 0;
		transition: opacity var(--duration-fast);
	}

	.card.show {
		visibility: visible;
		opacity: 1;
	}

	.card p {
		display: -webkit-box;
		-webkit-box-orient: vertical;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		overflow: hidden;
		overflow-wrap: anywhere;
		font-size: 14px;
		line-height: 1.4;
	}

	small {
		display: flex;
		flex: none;
		gap: 10px;
		font-size: 13px;
		font-variant-numeric: tabular-nums;
		color: var(--text-secondary);
	}

	small .failed {
		color: var(--error);
	}

	small .running {
		font-weight: 600;
		color: var(--success);
	}

	small .waiting {
		font-weight: 600;
		color: var(--info);
	}

	.list {
		top: 16px;
		padding: 6px;
		overflow-y: auto;
		scrollbar-width: thin;
		scrollbar-color: var(--border-hover, var(--border)) transparent;
		overscroll-behavior: contain;
	}

	/* Under a long strip the list opens upwards from the button */
	.list.up {
		top: auto;
		bottom: 0;
	}

	.day {
		padding: 8px 8px 4px;
		font-size: 13px;
		color: var(--text-muted);
	}

	.list button {
		display: flex;
		align-items: center;
		gap: 8px;
		width: 100%;
		min-height: 30px;
		padding: 0 8px;
		border-radius: var(--radius-md);
		text-align: left;
		font-size: 13px;
		color: var(--text-secondary);
		cursor: pointer;
	}

	/* No ground on hover: only the row being read has one */
	.list button:hover {
		color: var(--text-primary);
	}

	.list button[aria-current='true'] {
		font-weight: 600;
		color: var(--text-primary);
		background: var(--bg-muted);
	}

	.q {
		flex: 1;
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.picker {
		display: none;
		width: 100%;
		min-height: 44px;
		padding: 0 10px;
		font-size: 16px;
		color: var(--text-primary);
		background: var(--bg-base);
		border: 1px solid var(--border);
		border-radius: var(--radius-md);
	}

	@media (pointer: coarse) {
		.all,
		.list button {
			min-height: 44px;
		}
	}

	@container turns (max-width: 900px) {
		/* Stays under the pinned bars, so any prompt is one choice away */
		.prompts {
			padding: 8px 0;
			background: var(--bg-base);
		}

		.rail {
			display: none;
		}

		.picker {
			display: block;
		}
	}

	@media (prefers-reduced-motion: reduce) {
		.mark::before,
		.card {
			transition: none;
		}
	}
</style>
