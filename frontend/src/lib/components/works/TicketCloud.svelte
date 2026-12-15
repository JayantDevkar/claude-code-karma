<script lang="ts">
	// A ticket's recap, opened in place from a chip on /works
	import { onMount, tick } from 'svelte';
	import type { Work, WorkTicket } from '$lib/api-types';
	import { lastCommit, railStops, stageDate, ticketColumn } from '$lib/utils/works-chain';
	import { ago, needItems, repoHref, workHref } from '$lib/utils/works-view';
	import { assumedFor } from '$lib/utils/works-plan';
	import { flagTicket } from './WorkLineMap.svelte';

	interface Props {
		work: Work;
		ticket: WorkTicket;
		now: number;
		/** The chip it opened from, to place the cloud and give focus back */
		anchor: HTMLElement;
		onclose: () => void;
	}

	let { work, ticket, now, anchor, onclose }: Props = $props();

	/** Unfinished work with no commit for this long reads as quiet */
	const QUIET_HOURS = 6;

	let card = $state<HTMLElement | null>(null);
	let pos = $state({ top: 0, left: 0, below: true, sheet: false, arrow: 24 });

	const col = $derived(ticketColumn(work, ticket));
	const stops = $derived(railStops(ticket.stages));
	const far = $derived(stops.findIndex((s) => s.furthest));
	const last = $derived(lastCommit(ticket));
	const quietHours = $derived(last ? (now - Date.parse(last.at)) / 3.6e6 : NaN);

	const prText = $derived(
		ticket.branches.find((b) => b.pr)?.pr ??
			ticket.kept_branches.find((b) => b.pr)?.pr ??
			ticket.title.match(/\(PR (#\d+)\)/)?.[1] ??
			''
	);
	const prNum = $derived(prText.match(/#\d+/)?.[0] ?? '');
	const mainAt = $derived(stageDate(ticket.stages.find((s) => s.stage === 'main')?.at ?? ''));

	/** 1. Where it is, in a sentence */
	const where = $derived.by(() => {
		if (col === null || col === 'unread') return 'Stages not read';
		if (col === 'main') return mainAt ? `Merged to main on ${mainAt}` : 'Merged to main';
		if (col === 'dev') return 'On dev, not on main yet';
		if (col === 'pr') return `Pull request ${prNum || ''} open, not merged`.replace('  ', ' ');
		if (col === 'branch') return 'On a branch, no pull request yet';
		return ticket.branches.length ? 'Branch made, no commits yet' : 'Not started';
	});

	/** 2. Moving, quiet, finished or not begun */
	const pulse = $derived.by((): { tone: 'ok' | 'warn' | 'idle'; text: string } => {
		if (col === 'main') return { tone: 'idle', text: 'Finished' };
		if (!last) {
			const planned = (work.handover?.next ?? []).some((l) => l.includes(ticket.key));
			return {
				tone: 'idle',
				text: planned ? "Named in the lead's next steps" : 'Waiting its turn'
			};
		}
		if (quietHours >= QUIET_HOURS)
			return {
				tone: 'warn',
				text: `Quiet for ${ago(last.at, now).replace(' ago', '')}, unfinished`
			};
		return { tone: 'ok', text: `Moving: last commit ${ago(last.at, now)}` };
	});

	/** 3. Who worked on it, oldest first */
	const who = $derived.by(() => {
		const byId = new Map(work.sessions.map((s) => [s.id, s.name]));
		const names: string[] = [];
		for (const c of [...ticket.commits].reverse()) {
			const n = c.who || byId.get(c.session) || '';
			if (n && !names.includes(n)) names.push(n);
		}
		return names;
	});

	/** 4. What waits on you, and what is not backed */
	const needs = $derived(needItems(work).filter((n) => n.ticket === ticket.key));
	const claims = $derived(
		work.steps.filter(
			(s) => s.kind === 'check' && s.ticket === ticket.key && s.state === 'claimed'
		)
	);
	const flags = $derived(
		(work.flags?.lines ?? []).filter((f) => flagTicket(work, f.text) === ticket.key)
	);
	const assumed = $derived(assumedFor(work, ticket.key));
	const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
	const trust = $derived(
		[
			needs.length
				? {
						warn: true,
						text: plural(needs.length, 'question for you', 'questions for you')
					}
				: null,
			flags.length
				? {
						warn: true,
						text: plural(
							flags.length,
							"claim the record doesn't back",
							"claims the record doesn't back"
						)
					}
				: null,
			claims.length
				? {
						warn: false,
						text: plural(
							claims.length,
							'check claimed, no proof',
							'checks claimed, no proof'
						)
					}
				: null,
			assumed.length
				? {
						warn: false,
						text: plural(
							assumed.length,
							'assumption not checked',
							'assumptions not checked'
						)
					}
				: null
		].filter((x): x is { warn: boolean; text: string } => x !== null)
	);

	/** 5. What it produced */
	const made = $derived(
		[
			ticket.commit_count ? plural(ticket.commit_count, 'commit', 'commits') : 'No commits',
			prNum ? `PR ${prNum}` : ''
		].filter(Boolean)
	);

	function place() {
		const r = anchor.getBoundingClientRect();
		const vw = window.innerWidth;
		const vh = window.innerHeight;
		if (vw < 640) {
			pos = { top: 0, left: 0, below: true, sheet: true, arrow: 0 };
			return;
		}
		const w = 360;
		const h = card?.offsetHeight ?? 360;
		const left = Math.min(Math.max(12, r.left), vw - w - 12);
		const below = r.bottom + 10 + h < vh - 12 || r.top - 10 - h < 12;
		const top = below ? r.bottom + 10 : r.top - 10 - h;
		pos = {
			top,
			left,
			below,
			sheet: false,
			arrow: Math.min(Math.max(16, r.left + 20 - left), w - 24)
		};
	}

	function close() {
		// keep the element: once closed, the parent's value behind `anchor` is gone
		const el = anchor;
		onclose();
		// next tick, so no other Escape handler can take focus after it
		setTimeout(() => el.focus(), 0);
	}

	onMount(() => {
		place();
		void tick().then(() => {
			place();
			card?.querySelector<HTMLElement>('[data-cloud-title]')?.focus();
		});
		const key = (e: KeyboardEvent) => {
			if (e.key === 'Escape') {
				e.preventDefault();
				e.stopPropagation();
				close();
			}
		};
		const down = (e: PointerEvent) => {
			const t = e.target as Node;
			if (card && !card.contains(t) && !anchor.contains(t)) onclose();
		};
		const move = () => place();
		window.addEventListener('keydown', key, true);
		window.addEventListener('pointerdown', down, true);
		window.addEventListener('resize', move);
		window.addEventListener('scroll', move, true);
		return () => {
			window.removeEventListener('keydown', key, true);
			window.removeEventListener('pointerdown', down, true);
			window.removeEventListener('resize', move);
			window.removeEventListener('scroll', move, true);
		};
	});
</script>

{#if pos.sheet}
	<div class="fixed inset-0 z-40 bg-[var(--scrim)]" aria-hidden="true"></div>
{/if}
<div
	bind:this={card}
	role="dialog"
	aria-label="{ticket.key} at a glance"
	data-cloud={ticket.key}
	class="cloud fixed z-50 border border-[var(--border)] bg-[var(--bg-base)] shadow-[var(--cloud-shadow)] {pos.sheet
		? 'inset-x-0 bottom-0 rounded-t-2xl px-5 pt-3 pb-6'
		: 'w-[360px] rounded-xl p-4'}"
	style={pos.sheet ? '' : `top: ${pos.top}px; left: ${pos.left}px`}
	class:up={!pos.below}
>
	{#if pos.sheet}
		<div
			class="mx-auto mb-3 h-1 w-9 rounded-full bg-[var(--border-hover)]"
			aria-hidden="true"
		></div>
	{:else}
		<span
			aria-hidden="true"
			class="absolute h-2.5 w-2.5 rotate-45 border-[var(--border)] bg-[var(--bg-base)] {pos.below
				? '-top-[6px] border-t border-l'
				: '-bottom-[6px] border-r border-b'}"
			style="left: {pos.arrow}px"
		></span>
	{/if}

	<p class="font-mono text-xs text-[var(--text-secondary)]">{ticket.key}</p>
	<h2
		data-cloud-title
		tabindex="-1"
		class="mt-0.5 line-clamp-2 text-[15px] leading-snug font-semibold text-[var(--text-primary)] focus:outline-none"
		title={ticket.title}
	>
		{ticket.title || ticket.key}
	</h2>

	<dl class="mt-3 space-y-2.5 text-sm">
		<div class="flex items-center gap-3">
			<dt class="sr-only">Where it is</dt>
			<span
				class="relative flex w-14 shrink-0 items-center justify-between"
				aria-hidden="true"
			>
				<span class="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-[var(--border)]"
				></span>
				{#each stops as s, i (s.stage)}
					<span
						class="relative h-2 w-2 rounded-full {i <= far
							? 'bg-[var(--text-primary)]'
							: 'border border-[var(--border-hover)] bg-[var(--bg-base)]'}"
					></span>
				{/each}
			</span>
			<dd class="text-[var(--text-primary)]">{where}</dd>
		</div>
		<div class="flex items-center gap-3">
			<dt class="sr-only">Moving or stuck</dt>
			<span class="flex w-14 shrink-0 justify-center" aria-hidden="true">
				<span
					class="h-2 w-2 rounded-full {pulse.tone === 'ok'
						? 'bg-[var(--success)]'
						: pulse.tone === 'warn'
							? 'bg-[var(--warning)]'
							: 'bg-[var(--border-hover)]'}"
				></span>
			</span>
			<dd
				class={pulse.tone === 'warn'
					? 'text-[var(--warning)]'
					: 'text-[var(--text-primary)]'}
			>
				{pulse.text}
			</dd>
		</div>
		<div class="flex items-start gap-3">
			<dt class="w-14 shrink-0 text-xs leading-5 text-[var(--text-secondary)]">Who</dt>
			<dd
				class="min-w-0 font-mono text-[13px] text-[var(--text-primary)] [overflow-wrap:anywhere]"
			>
				{who.length ? who.join(', then ') : 'Nobody yet'}
			</dd>
		</div>
		<div class="flex items-start gap-3">
			<dt class="w-14 shrink-0 text-xs leading-5 text-[var(--text-secondary)]">You</dt>
			<dd class="min-w-0 space-y-0.5">
				{#each trust as t (t.text)}
					<p class={t.warn ? 'text-[var(--warning)]' : 'text-[var(--text-primary)]'}>
						{t.text}
					</p>
				{:else}
					<p class="text-[var(--text-secondary)]">Nothing waiting on you</p>
				{/each}
			</dd>
		</div>
		<div class="flex items-start gap-3">
			<dt class="w-14 shrink-0 text-xs leading-5 text-[var(--text-secondary)]">Made</dt>
			<dd class="text-[var(--text-primary)]">{made.join(', ')}</dd>
		</div>
	</dl>

	<div class="mt-4 flex flex-wrap items-center gap-2 border-t border-[var(--border)] pt-3">
		<a
			href={repoHref(work, ticket.repo, ticket.key)}
			class="inline-flex min-h-9 items-center rounded-lg bg-[var(--text-primary)] px-3 text-[13px] font-medium text-[var(--bg-base)] hover:opacity-90"
			>Open ticket</a
		>
		<a
			href={workHref(work)}
			class="inline-flex min-h-9 items-center rounded-lg border border-[var(--border)] px-3 text-[13px] text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
			>Open {work.key}</a
		>
		<button
			type="button"
			onclick={close}
			class="ml-auto inline-flex min-h-9 items-center px-2 text-[13px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
			>Close</button
		>
	</div>
</div>

<style>
	.cloud {
		animation: grow 0.18s cubic-bezier(0.2, 0.8, 0.2, 1);
		transform-origin: 24px 0;
	}
	.cloud.up {
		transform-origin: 24px 100%;
	}
	@keyframes grow {
		from {
			opacity: 0;
			transform: scale(0.94);
		}
		to {
			opacity: 1;
			transform: none;
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.cloud {
			animation: none;
		}
	}
</style>
