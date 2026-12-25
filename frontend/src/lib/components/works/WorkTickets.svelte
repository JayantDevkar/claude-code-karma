<script lang="ts">
	// A Work's tickets two ways, by the lead's order or as the plan's path
	import { goto } from '$app/navigation';
	import { page } from '$app/stores';
	import type { Work, WorkTicket } from '$lib/api-types';
	import { lastCommit } from '$lib/utils/works-chain';
	import {
		assumedFor,
		planDeps,
		planPath,
		type Phase,
		type PlanItem
	} from '$lib/utils/works-plan';
	import { ago, repoHref } from '$lib/utils/works-view';
	import TicketCloud from './TicketCloud.svelte';

	interface Props {
		work: Work;
		now: number;
		/** The ticket the page's top already tells, left out of By order */
		heroKey?: string;
	}

	let { work, now, heroKey = '' }: Props = $props();

	const view = $derived($page.url.searchParams.get('tickets') === 'plan' ? 'plan' : 'order');
	function setView(v: 'order' | 'plan') {
		const url = new URL($page.url);
		if (v === 'plan') url.searchParams.set('tickets', 'plan');
		else url.searchParams.delete('tickets');
		void goto(url, { replaceState: true, noScroll: true, keepFocus: true });
	}

	const path = $derived(planPath(work));
	const deps = $derived(planDeps(work));
	const by = (p: Phase) => path.filter((i) => i.phase === p);
	const done = $derived(by('done'));
	const started = $derived(by('now'));
	const next = $derived(by('next'));
	const later = $derived(by('later'));
	const alsoStarted = $derived(started.filter((i) => i.ticket.key !== heroKey));

	const waitsOn = (key: string) =>
		deps.filter(
			(d) => d.to === key && path.find((i) => i.ticket.key === d.from)?.phase !== 'done'
		);
	const assumed = (key: string) => assumedFor(work, key).length;
	const QUIET_H = 6;
	const quiet = (t: WorkTicket) => {
		const c = lastCommit(t);
		return !!c && (now - Date.parse(c.at)) / 3.6e6 >= QUIET_H;
	};

	// A plain click opens the ticket's recap in place; a modified click follows the link
	let cloud = $state<{ ticket: WorkTicket; el: HTMLElement } | null>(null);
	function open(e: MouseEvent, ticket: WorkTicket) {
		if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
		e.preventDefault();
		const el = e.currentTarget as HTMLElement;
		cloud = cloud?.ticket === ticket ? null : { ticket, el };
	}

	// By plan: one path, done to later, wrapped to the width it has
	const CARD_W = 148;
	const CARD_H = 104;
	const GAP_X = 30;
	const BAND = 26;
	const GAP_Y = 30;
	let mapW = $state(0);
	const cols = $derived(Math.max(2, Math.floor((mapW - 18 + GAP_X) / (CARD_W + GAP_X))));
	const cellW = $derived(
		mapW ? Math.max(120, Math.floor((mapW - 18 - (cols - 1) * GAP_X) / cols)) : CARD_W
	);
	const rowH = BAND + CARD_H + GAP_Y;
	/** Room on the left for a wrapped row's arrow to come in from the side */
	const PAD = 18;
	const at = (i: number) => ({
		x: PAD + (i % cols) * (cellW + GAP_X),
		y: Math.floor(i / cols) * rowH + BAND
	});
	const mapH = $derived(Math.ceil(path.length / cols) * rowH - GAP_Y + 4);
	const PHASE_WORD: Record<Phase, string> = {
		done: 'Done',
		now: 'Being built',
		next: "Next, in the lead's order",
		later: 'Not in the plan yet'
	};
	/** A link from one card to the next: the plan's order, never into the unordered rest */
	const links = $derived.by(() => {
		const out: { d: string; dashed: boolean; label: string }[] = [];
		for (let i = 0; i < path.length - 1; i++) {
			const a = path[i];
			const b = path[i + 1];
			if (b.phase === 'later') continue;
			const p = at(i);
			const q = at(i + 1);
			const label = `From ${a.ticket.key} to ${b.ticket.key}`;
			if (p.y === q.y) {
				out.push({
					d: `M ${p.x + cellW} ${p.y + CARD_H / 2} L ${q.x - 5} ${q.y + CARD_H / 2}`,
					dashed: a.phase !== b.phase,
					label
				});
			} else {
				// down from the card, back along the gap, in from the left of the next row
				const midY = p.y + CARD_H + GAP_Y / 2;
				const side = PAD - 10;
				out.push({
					d: `M ${p.x + cellW / 2} ${p.y + CARD_H} L ${p.x + cellW / 2} ${midY} L ${side} ${midY} L ${side} ${q.y + CARD_H / 2} L ${q.x - 5} ${q.y + CARD_H / 2}`,
					dashed: a.phase !== b.phase,
					label
				});
			}
		}
		return out;
	});
	const phaseStart = (i: number) => i === 0 || path[i - 1].phase !== path[i].phase;
	const phaseCount = (p: Phase) => path.filter((i) => i.phase === p).length;

	const CARD: Record<Phase, string> = {
		done: 'border border-[var(--border)] bg-[var(--bg-subtle)]',
		now: 'border-2 border-[var(--success)] bg-[var(--success-subtle)]',
		next: 'border-[1.5px] border-[var(--text-primary)] bg-[var(--bg-base)]',
		later: 'border border-dashed border-[var(--border-hover)] bg-[var(--bg-base)]'
	};
</script>

{#snippet tag(item: PlanItem)}
	{#if item.phase === 'done'}
		<span class="font-medium text-[var(--accent)]"
			>{item.pr ? `${item.pr} merged` : 'merged'}</span
		>
	{:else if item.phase === 'now'}
		<span
			class="font-medium {quiet(item.ticket)
				? 'text-[var(--warning)]'
				: 'text-[var(--success)]'}"
			>{quiet(item.ticket)
				? `quiet ${ago(lastCommit(item.ticket)!.at, now).replace(' ago', '')}`
				: 'moving'}</span
		>
	{:else if item.phase === 'next'}
		<span class="font-medium text-[var(--text-primary)]"
			>{item.rank === 1
				? 'first'
				: `${item.rank}${item.rank === 2 ? 'nd' : item.rank === 3 ? 'rd' : 'th'}`}</span
		>
	{/if}
{/snippet}

{#snippet extras(item: PlanItem)}
	{@const w = waitsOn(item.ticket.key)}
	{@const n = assumed(item.ticket.key)}
	{#if w.length || n}
		<span class="mt-auto flex flex-wrap gap-1.5 pt-1.5">
			{#if w.length}
				<span class="text-xs text-[var(--text-secondary)]"
					>waits on <span class="font-mono">{w.map((d) => d.from).join(', ')}</span></span
				>
			{/if}
			{#if n}
				<span
					class="rounded-full border border-dashed border-[var(--text-secondary)] px-2 text-xs leading-5 text-[var(--text-primary)]"
					>{n} assumed</span
				>
			{/if}
		</span>
	{/if}
{/snippet}

{#snippet link(item: PlanItem, cls: string, body: import('svelte').Snippet)}
	<a
		href={repoHref(work, item.ticket.repo, item.ticket.key)}
		data-ticket={item.ticket.key}
		aria-haspopup="dialog"
		aria-expanded={cloud?.ticket === item.ticket}
		onclick={(e) => open(e, item.ticket)}
		ondblclick={(e) => {
			cloud = null;
			void goto((e.currentTarget as HTMLAnchorElement).href, { noScroll: true });
		}}
		class="{cls} transition-[border-color,box-shadow] hover:shadow-[var(--lift-shadow)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] {cloud?.ticket ===
		item.ticket
			? 'shadow-[var(--lift-shadow)]'
			: ''}"
	>
		{@render body()}
	</a>
{/snippet}

<section aria-labelledby="tickets-h" class="flex flex-col gap-5">
	<div class="flex flex-wrap items-center gap-x-4 gap-y-2">
		<h2 id="tickets-h" class="text-base font-semibold text-[var(--text-primary)]">Tickets</h2>
		<span class="text-[13px] text-[var(--text-secondary)]"
			>{work.tickets.length} in this Work</span
		>
		<div
			role="group"
			aria-label="Show the tickets"
			class="ml-auto inline-flex gap-0.5 rounded-[10px] bg-[var(--bg-muted)] p-[3px]"
		>
			{#each [['order', 'By order'], ['plan', 'By plan']] as [v, word] (v)}
				<button
					type="button"
					aria-pressed={view === v}
					onclick={() => setView(v as 'order' | 'plan')}
					class="min-h-9 rounded-lg px-3.5 text-[13px] {view === v
						? 'bg-[var(--bg-base)] font-medium text-[var(--text-primary)] shadow-[var(--shadow-sm)]'
						: 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'}"
					>{word}</button
				>
			{/each}
		</div>
	</div>

	{#if !work.tickets.length}
		<p class="text-sm text-[var(--text-secondary)]">
			No tickets yet. They show here once the lead lists them.
		</p>
	{:else if view === 'order'}
		<div class="flex flex-col gap-7">
			{#if alsoStarted.length}
				<div class="flex flex-col gap-3">
					<h3 class="text-[13px] font-semibold text-[var(--text-primary)]">
						Also being built <span class="font-normal text-[var(--text-secondary)]"
							>{alsoStarted.length}</span
						>
					</h3>
					<ol class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
						{#each alsoStarted as item (item.ticket.key)}
							<li class="flex">
								{#snippet body()}
									<span class="flex justify-between gap-2 text-xs">
										<span class="font-mono text-[var(--text-secondary)]"
											>{item.ticket.key}</span
										>
										{@render tag(item)}
									</span>
									<span
										class="line-clamp-3 text-[15px] leading-snug font-medium text-[var(--text-primary)]"
										>{item.ticket.title}</span
									>
									{@render extras(item)}
								{/snippet}
								{@render link(
									item,
									`flex min-h-32 w-full flex-col gap-2 rounded-xl p-4 ${CARD.now}`,
									body
								)}
							</li>
						{/each}
					</ol>
				</div>
			{/if}

			<div class="flex flex-col gap-3">
				<h3 class="text-[13px] font-semibold text-[var(--text-primary)]">
					Next, in the lead's order
				</h3>
				{#if next.length}
					<ol class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
						{#each next.slice(0, 4) as item (item.ticket.key)}
							<li class="flex">
								{#snippet body()}
									<span class="flex justify-between gap-2 text-xs">
										<span class="font-mono text-[var(--text-secondary)]"
											>{item.rank}. {item.ticket.key}</span
										>
										{#if item.rank === 1 && !waitsOn(item.ticket.key).length}
											<span class="font-medium text-[var(--text-primary)]"
												>can start now</span
											>
										{/if}
									</span>
									<span
										class="line-clamp-3 text-[15px] leading-snug font-medium text-[var(--text-primary)]"
										>{item.ticket.title}</span
									>
									{@render extras(item)}
								{/snippet}
								{@render link(
									item,
									`flex min-h-36 w-full flex-col gap-2 rounded-xl p-4 ${item.rank === 1 ? CARD.next : 'border border-[var(--border)] bg-[var(--bg-base)] hover:border-[var(--border-hover)]'}`,
									body
								)}
							</li>
						{/each}
					</ol>
				{:else}
					<p class="text-sm text-[var(--text-secondary)]">
						The lead's handover names no ticket that is still to do.
					</p>
				{/if}
			</div>

			<div class="grid grid-cols-1 gap-x-10 gap-y-7 lg:grid-cols-2">
				<div>
					<h3 class="mb-1 text-[13px] font-semibold text-[var(--text-primary)]">
						Waiting their turn <span class="font-normal text-[var(--text-secondary)]"
							>{later.length + Math.max(0, next.length - 4)}</span
						>
					</h3>
					<ul class="divide-y divide-[var(--border)]">
						{#each [...next.slice(4), ...later] as item (item.ticket.key)}
							<li>
								{#snippet body()}
									<span
										class="w-14 shrink-0 font-mono text-xs text-[var(--text-secondary)]"
										>{item.ticket.key}</span
									>
									<span
										class="min-w-0 flex-1 truncate text-sm text-[var(--text-primary)]"
										>{item.short}</span
									>
									{#if assumed(item.ticket.key)}
										<span
											class="shrink-0 rounded-full border border-dashed border-[var(--text-secondary)] px-2 text-xs leading-5"
											>{assumed(item.ticket.key)} assumed</span
										>
									{/if}
								{/snippet}
								{@render link(
									item,
									'-mx-2 flex min-h-11 items-center gap-3 rounded-lg px-2 hover:bg-[var(--bg-subtle)]',
									body
								)}
							</li>
						{:else}
							<li class="py-2 text-sm text-[var(--text-secondary)]">None</li>
						{/each}
					</ul>
				</div>
				<div>
					<h3 class="mb-3 text-[13px] font-semibold text-[var(--text-primary)]">
						Done <span class="font-normal text-[var(--text-secondary)]"
							>{done.length} merged to main</span
						>
					</h3>
					{#if done.length}
						<ul class="flex flex-wrap gap-2">
							{#each [...done].reverse() as item (item.ticket.key)}
								<li>
									{#snippet body()}
										<span class="font-medium text-[var(--accent)]"
											>{item.pr || item.ticket.key}</span
										>
										<span class="text-[var(--text-primary)]"
											>{item.pr
												? `${item.ticket.key} `
												: ''}{item.short}</span
										>
									{/snippet}
									{@render link(
										item,
										'inline-flex min-h-9 max-w-[22rem] items-center gap-2 truncate rounded-full border border-[var(--border)] px-3 text-[13px] hover:border-[var(--border-hover)]',
										body
									)}
								</li>
							{/each}
						</ul>
					{:else}
						<p class="text-sm text-[var(--text-secondary)]">Nothing merged yet.</p>
					{/if}
				</div>
			</div>
		</div>
	{:else}
		<div bind:clientWidth={mapW} class="w-full">
			{#if mapW}
				<div class="relative" style="height: {mapH}px">
					<svg
						class="pointer-events-none absolute inset-0 overflow-visible"
						width={mapW}
						height={mapH}
						aria-hidden="true"
					>
						<defs>
							<marker
								id="plan-head"
								viewBox="0 0 8 8"
								refX="7"
								refY="4"
								markerWidth="7"
								markerHeight="7"
								orient="auto"
								><path d="M0 0 L8 4 L0 8 Z" fill="var(--text-secondary)" /></marker
							>
						</defs>
						{#each links as l (l.label)}
							<path
								d={l.d}
								fill="none"
								stroke="var(--text-secondary)"
								stroke-width="1.5"
								stroke-linejoin="round"
								stroke-dasharray={l.dashed ? '4 4' : undefined}
								marker-end="url(#plan-head)"
							/>
						{/each}
					</svg>
					<ol aria-label="Every ticket, from done to not planned">
						{#each path as item, i (item.ticket.key)}
							{@const p = at(i)}
							<li
								class="absolute"
								style="left: {p.x}px; top: {p.y}px; width: {cellW}px"
							>
								{#if phaseStart(i)}
									<p
										class="absolute -top-[24px] left-0 w-max text-xs font-semibold text-[var(--text-primary)]"
									>
										{PHASE_WORD[item.phase]}
										<span class="font-normal text-[var(--text-secondary)]"
											>{phaseCount(item.phase)}</span
										>
									</p>
								{/if}
								{#snippet body()}
									<span
										class="flex items-baseline justify-between gap-1.5 text-xs"
									>
										<span
											class="font-mono font-medium text-[var(--text-primary)]"
											>{item.ticket.key}</span
										>
										{@render tag(item)}
									</span>
									<span
										class="line-clamp-2 text-[13px] leading-[1.3] {item.phase ===
										'done'
											? 'text-[var(--text-secondary)]'
											: 'text-[var(--text-primary)]'}">{item.short}</span
									>
									{@render extras(item)}
								{/snippet}
								{@render link(
									item,
									`flex w-full flex-col gap-1 rounded-[10px] px-3 py-2.5 ${CARD[item.phase]}`,
									body
								)}
							</li>
						{/each}
					</ol>
				</div>
				<p class="mt-4 flex flex-wrap gap-x-5 gap-y-1 text-xs text-[var(--text-secondary)]">
					<span>Solid arrows: the order it happened, or the lead's order</span>
					<span>Dashed: where one stage hands to the next</span>
					<span>No arrow: nobody has ordered it yet</span>
				</p>
			{/if}
		</div>
	{/if}
</section>

{#if cloud}
	<TicketCloud
		{work}
		ticket={cloud.ticket}
		{now}
		anchor={cloud.el}
		onclose={() => (cloud = null)}
	/>
{/if}

<style>
	/* each card is exactly one height on the map, so the arrows meet it */
	ol[aria-label] :global(a) {
		height: 104px;
	}
</style>
