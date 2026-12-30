<script lang="ts">
	import { tick, untrack } from 'svelte';
	import { formatDate } from '$lib/utils';
	import {
		formatClock,
		formatOffset,
		promptLine,
		turnWork,
		type ConversationTurn
	} from './conversation-turns';

	interface Props {
		turns: ConversationTurn[];
		shownId: string;
		/** The turn the session waits on the reader in, if it waits */
		waitingId: string | null;
		start: string;
		onPick: (id: string) => void;
	}

	let { turns, shownId, waitingId, start, onPick }: Props = $props();

	const rows = $derived(
		turns.map((turn) => {
			const work = turnWork(turn);
			const at = turn.prompt?.timestamp ?? start;
			return {
				id: turn.id,
				text: promptLine(turn),
				at,
				clock: formatClock(at, start),
				files: work.files.length,
				failed: work.failedCommands.length,
				waiting: turn.id === waitingId
			};
		})
	);

	let list: HTMLOListElement | undefined = $state();

	// No taller than what is left of the window below its top (72px once it sticks)
	let cap = $state<number | null>(null);
	function measure() {
		if (!list) return;
		const top = Math.max(list.getBoundingClientRect().top, 72);
		cap = Math.max(120, window.innerHeight - top - 16);
	}

	async function settle(id: string) {
		await tick();
		measure();
		await tick();
		reveal(id);
	}

	// Scrolls the list only, never the page
	function reveal(id: string) {
		const row = list?.querySelector<HTMLElement>(`[data-row="${CSS.escape(id)}"]`);
		if (!list || !row) return;
		const box = list.getBoundingClientRect();
		const at = row.getBoundingClientRect();
		if (at.top < box.top) list.scrollTop -= box.top - at.top;
		else if (at.bottom > box.bottom) list.scrollTop += at.bottom - box.bottom;
	}

	$effect(() => {
		const id = shownId;
		if (list) untrack(() => settle(id));
	});

	// The list has no size while its tab is hidden, so it also reveals when it gets one
	$effect(() => {
		if (!list || typeof ResizeObserver === 'undefined') return;
		let height = 0;
		const observer = new ResizeObserver(([entry]) => {
			if (!height && entry.contentRect.height) settle(shownId);
			height = entry.contentRect.height;
		});
		observer.observe(list);
		return () => observer.disconnect();
	});

	// One tab stop for the whole list; arrows move inside it
	function onKeydown(e: KeyboardEvent) {
		const at = rows.findIndex((r) => r.id === shownId);
		const to = {
			ArrowUp: at - 1,
			ArrowDown: at + 1,
			Home: 0,
			End: rows.length - 1
		}[e.key];
		if (to === undefined) return;
		e.preventDefault();
		const row = rows[to];
		if (!row) return;
		onPick(row.id);
		tick().then(() =>
			list
				?.querySelector<HTMLElement>(`[data-row="${CSS.escape(row.id)}"]`)
				?.focus({ preventScroll: true })
		);
	}
</script>

<svelte:window onscroll={measure} onresize={measure} />

<nav class="turn-list" aria-label="Prompts">
	<ol class="rows" bind:this={list} style:max-height={cap === null ? null : `${cap}px`}>
		{#each rows as row (row.id)}
			<li>
				<button
					type="button"
					data-row={row.id}
					aria-current={row.id === shownId ? 'true' : undefined}
					tabindex={row.id === shownId ? 0 : -1}
					onclick={() => onPick(row.id)}
					onkeydown={onKeydown}
				>
					<span class="text">{row.text}</span>
					<span class="marks">
						<span title="{formatDate(row.at)} ({formatOffset(row.at, start)})"
							>{row.clock}</span
						>
						{#if row.waiting}<span class="waiting">Waiting on you</span>{/if}
						{#if row.files}<span>{row.files} {row.files === 1 ? 'file' : 'files'}</span
							>{/if}
						{#if row.failed}<span class="failed">{row.failed} failed</span>{/if}
					</span>
				</button>
			</li>
		{/each}
	</ol>
	<select
		class="picker"
		aria-label="Prompt"
		value={shownId}
		onchange={(e) => onPick(e.currentTarget.value)}
	>
		{#each rows as row (row.id)}
			<option value={row.id}
				>{row.clock}{row.waiting ? ' (waiting on you)' : ''} {row.text}</option
			>
		{/each}
	</select>
</nav>

<style>
	.turn-list {
		min-width: 0;
		/* Below the sticky top bar (56px) */
		position: sticky;
		top: 72px;
	}

	.rows {
		max-height: calc(100vh - 88px);
		overflow-y: auto;
		/* Room for the focus ring, which the scroll box would otherwise clip */
		padding: 4px;
	}

	button {
		display: block;
		width: 100%;
		margin-bottom: 2px;
		padding: 10px 12px;
		border-radius: var(--radius-lg);
		text-align: left;
		cursor: pointer;
	}

	button:hover {
		background: var(--bg-subtle);
	}

	button[aria-current='true'] {
		background: var(--accent-subtle);
		box-shadow: inset 3px 0 0 var(--accent);
	}

	button[aria-current='true']:focus-visible {
		outline: 2px solid var(--accent);
		outline-offset: 1px;
	}

	.text {
		display: -webkit-box;
		-webkit-box-orient: vertical;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		overflow: hidden;
		overflow-wrap: anywhere;
		font-size: 15px;
		line-height: 1.4;
		color: var(--text-primary);
	}

	button[aria-current='true'] .text {
		font-weight: 600;
	}

	.marks {
		display: flex;
		flex-wrap: wrap;
		gap: 0 10px;
		margin-top: 3px;
		font-size: 13px;
		font-variant-numeric: tabular-nums;
		/* Secondary, not muted: muted is under 4.5:1 on the selected tint */
		color: var(--text-secondary);
	}

	.waiting {
		font-weight: 600;
		color: var(--info);
	}

	.failed {
		color: var(--error);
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

	@container turns (max-width: 900px) {
		.turn-list {
			position: static;
		}

		.rows {
			display: none;
		}

		.picker {
			display: block;
		}
	}
</style>
