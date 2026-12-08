<script lang="ts">
	import type { Work, WorkCommit } from '$lib/api-types';
	import { boxPlan, credit, repoWorkers, type BoxPlan } from '$lib/utils/works-chain';
	import { mapLayout } from '$lib/utils/works-map';
	import {
		BOX_TICKET,
		boxHeight,
		COMPACT,
		FULL,
		mapGeometry
	} from '$lib/utils/works-map-geometry';
	import {
		ago,
		needItems,
		repoHref,
		repoState,
		workRepos,
		type ViewTone
	} from '$lib/utils/works-view';
	import CreditLine from './CreditLine.svelte';
	import RepoMark from './RepoMark.svelte';
	import StateChip from './StateChip.svelte';
	import TicketBlock from './TicketBlock.svelte';

	interface Props {
		work: Work;
		/** local-agent joined the record; without it the agents were not read */
		joined: boolean;
		/** The repo whose panel is open */
		activeRepo?: string;
		/** Small nodes, for when a panel takes half the width */
		compact?: boolean;
		now: number;
	}

	let { work, joined, activeRepo, compact = false, now }: Props = $props();

	/** How many of who works here a box names */
	const NAMED = 2;

	interface Card {
		repo: string;
		part: string;
		tone: ViewTone;
		label: string;
		needs: number;
		href: string;
		/** What the repo feeds, at most two lines; the full text is in each title */
		feeds: { text: string; title: string }[];
		plan: BoxPlan;
		names: string[];
		/** How many more work here than are named */
		others: number;
		/** A live agent works here */
		agent: boolean;
	}

	function feeds(repo: string, known: Set<string>): Card['feeds'] {
		const targets = new Map<string, string[]>();
		for (const part of work.parts.filter((p) => p.repo === repo)) {
			for (const feed of part.feeds.filter((f) => known.has(f.repo))) {
				const labels = targets.get(feed.repo) ?? [];
				if (feed.label.trim()) labels.push(feed.label.trim());
				targets.set(feed.repo, labels);
			}
		}
		const lines = [...targets].map(([to, labels]) =>
			labels.length ? `→ ${to}: ${labels.join(' · ')}` : `→ ${to}`
		);
		if (lines.length <= 2) return lines.map((text) => ({ text, title: text }));
		return [
			{ text: lines[0], title: lines[0] },
			{ text: `→ and ${lines.length - 1} more`, title: lines.slice(1).join('\n') }
		];
	}

	function card(repo: string, known: Set<string>): Card {
		const workers = repoWorkers(work, repo);
		return {
			repo,
			part: work.parts.find((p) => p.repo === repo)?.part ?? '',
			...repoState(work, repo),
			needs: needItems(work, { repo }).length,
			href: repoHref(work, repo),
			feeds: feeds(repo, known),
			plan: boxPlan(work, repo),
			names: workers.slice(0, NAMED).map((w) => w.who || w.id.slice(0, 8)),
			others: Math.max(0, workers.length - NAMED),
			agent: workers.some((w) => w.agent)
		};
	}

	const creditText = (commit: WorkCommit) =>
		[credit(work, commit).words, ago(commit.at, now)].filter(Boolean).join(' · ');

	const layout = $derived(mapLayout(work));
	const size = $derived(compact ? COMPACT : FULL);
	const cards = $derived.by(() => {
		const known = new Set(workRepos(work));
		return [...known].map((repo) => card(repo, known));
	});
	const cardOf = $derived(new Map(cards.map((c) => [c.repo, c])));
	const heights = $derived(new Map(cards.map((c) => [c.repo, boxHeight(c.plan)])));
	const drawing = $derived(
		layout ? mapGeometry(work, layout, size, compact ? undefined : heights) : null
	);
</script>

{#snippet node(c: Card, fixed: boolean)}
	{@const active = c.repo === activeRepo}
	{#if compact}
		<a
			href={c.href}
			data-repo={c.repo}
			data-sveltekit-noscroll
			aria-current={active ? 'true' : undefined}
			class="flex h-full w-full flex-col justify-center overflow-hidden rounded-xl border bg-[var(--bg-base)] px-2.5 hover:bg-[var(--bg-subtle)] {active
				? 'border-[var(--text-primary)] shadow-[0_0_0_1px_var(--text-primary)]'
				: 'border-[var(--border-hover)] hover:border-[var(--text-faint)]'}"
		>
			<span class="flex min-w-0 items-center gap-2">
				<RepoMark tone={c.tone} repo={c.repo} label={c.label} />
				<span
					aria-hidden="true"
					class="line-clamp-2 min-w-0 text-sm leading-tight font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]"
					title={c.repo}>{c.repo}</span
				>
			</span>
		</a>
	{:else}
		<div
			data-box={c.repo}
			class="w-full overflow-hidden rounded-xl border bg-[var(--bg-base)] px-3 py-1.5 {fixed
				? 'h-full'
				: ''} {active
				? 'border-[var(--text-primary)] shadow-[0_0_0_1px_var(--text-primary)]'
				: 'border-[var(--border-hover)]'}"
		>
			<div class="flex h-5 min-w-0 items-center justify-between gap-2">
				<a
					href={c.href}
					data-repo={c.repo}
					data-opener="repo:{c.repo}"
					data-sveltekit-noscroll
					aria-current={active ? 'true' : undefined}
					class="min-w-0 truncate text-sm font-semibold text-[var(--text-primary)] hover:underline"
					title={c.repo}>{c.repo}</a
				>
				{#if c.needs}
					<span
						aria-hidden="true"
						class="inline-flex h-5 min-w-5 shrink-0 items-center justify-center rounded-full bg-[var(--accent)] px-1.5 text-xs font-bold text-[var(--bg-base)]"
						>{c.needs}</span
					>
					<span class="sr-only"
						>{c.needs === 1 ? '1 thing needs you' : `${c.needs} things need you`}</span
					>
				{/if}
			</div>
			<div
				data-workers
				class="flex h-[22px] min-w-0 items-center gap-1 text-[11px] leading-4 text-[var(--text-secondary)]"
			>
				{#if c.names.length}
					<span data-workers-names class="min-w-0 truncate" title={c.names.join(', ')}
						>{c.names.join(', ')}</span
					>
					{#if c.others}
						<span
							data-workers-more
							aria-hidden="true"
							class="shrink-0 text-[var(--text-muted)]">+{c.others}</span
						>
						<span class="sr-only"
							>{c.others === 1 ? '1 more session' : `${c.others} more sessions`}</span
						>
					{/if}
				{:else}
					<span class="text-[var(--text-muted)]"
						>{joined ? 'No agent' : 'Agents not read'}</span
					>
				{/if}
				{#if c.agent}
					<span class="ml-auto flex shrink-0"
						><StateChip tone={c.tone} label={c.label} /></span
					>
				{/if}
			</div>
			<span
				class="line-clamp-2 text-xs text-[var(--text-secondary)]"
				title={c.part || undefined}>{c.part || 'No part recorded yet'}</span
			>
			{#each c.feeds as feed, i (i)}
				<span
					data-feed
					class="block truncate text-[11px] leading-4 text-[var(--text-secondary)]"
					title={feed.title}>{feed.text}</span
				>
			{/each}
			{#each c.plan.shown as ticket (ticket.key)}
				<!-- the side padding keeps a link's focus ring inside the clip -->
				<div
					data-box-ticket={ticket.key}
					class="-mx-1 overflow-hidden px-1 pt-1.5"
					style:height="{BOX_TICKET}px"
				>
					<div class="border-t border-[var(--border)] pt-1.5">
						<TicketBlock {work} {ticket} {now} />
					</div>
				</div>
			{/each}
			{#if c.plan.more}
				<div class="pt-1.5">
					<div class="border-t border-[var(--border)] pt-1.5 text-xs leading-[18px]">
						<a
							href={c.href}
							data-more
							data-sveltekit-noscroll
							class="text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:underline"
							>and {c.plan.more} more<span class="sr-only">
								tickets in {c.repo}</span
							></a
						>
					</div>
				</div>
			{/if}
			{#if c.plan.repoLast || c.plan.repoNext}
				<div class="pt-1.5">
					<div
						class="grid gap-1.5 border-t border-[var(--border)] pt-1.5 text-xs leading-[18px]"
					>
						{#if c.plan.repoLast}
							{@const last = c.plan.repoLast}
							<div data-repo-last class="grid grid-cols-[62px_minmax(0,1fr)] gap-1.5">
								<span class="text-[var(--text-muted)]">Last done</span>
								<span class="block min-w-0">
									<span
										class="block truncate text-[var(--text-primary)]"
										title={last.subject}>{last.subject}</span
									>
									<span
										data-credit
										class="block h-9 overflow-hidden"
										title={creditText(last)}
									>
										<CreditLine {work} commit={last} {now} plain />
									</span>
								</span>
							</div>
						{/if}
						{#if c.plan.repoNext}
							<div data-repo-next class="grid grid-cols-[62px_minmax(0,1fr)] gap-1.5">
								<span class="text-[var(--text-muted)]">Next</span>
								<span
									class="block min-w-0 truncate text-[var(--text-primary)]"
									title={c.plan.repoNext.text}>{c.plan.repoNext.text}</span
								>
							</div>
						{/if}
					</div>
				</div>
			{/if}
		</div>
	{/if}
{/snippet}

<div data-map-box data-compact={compact ? 'true' : 'false'} class="overflow-x-auto">
	{#if drawing && layout}
		<div class="relative" style:width="{drawing.width}px" style:height="{drawing.height}px">
			<svg
				data-map
				aria-hidden="true"
				class="pointer-events-none absolute inset-0"
				width={drawing.width}
				height={drawing.height}
				viewBox="0 0 {drawing.width} {drawing.height}"
			>
				{#each drawing.flows as f, i (i)}
					<path
						data-flow
						d={f.d}
						fill="none"
						stroke-width="1.5"
						stroke-linejoin="round"
						style:stroke="var(--text-muted)"
					/>
					<path data-flow-head d={f.head} style:fill="var(--text-muted)" />
				{/each}
				{#each drawing.routes as r (r.n)}
					<path
						data-route={r.n}
						d={r.d}
						fill="none"
						stroke-width="2"
						stroke-linejoin="round"
						stroke-dasharray={r.open ? '5 4' : undefined}
						style:stroke={r.open ? 'var(--warning)' : 'var(--text-muted)'}
					/>
				{/each}
				{#each drawing.routes as r (r.n)}
					<g data-handoff-n={r.n}>
						<circle
							cx={r.mark[0]}
							cy={r.mark[1]}
							r={size.r}
							stroke-width="1"
							stroke-dasharray={r.open ? '3 2' : undefined}
							style:fill="var(--bg-base)"
							style:stroke={r.open ? 'var(--warning)' : 'var(--text-muted)'}
						/>
						<text
							x={r.mark[0]}
							y={r.mark[1]}
							text-anchor="middle"
							dominant-baseline="central"
							font-size={compact ? 10 : 12}
							font-weight="700"
							style:fill={r.open ? 'var(--warning)' : 'var(--text-secondary)'}
							>{r.n}</text
						>
					</g>
				{/each}
			</svg>
			<ul aria-label="Repos">
				{#each layout.nodes as n (n.repo)}
					{@const spot = drawing.nodes.get(n.repo)!}
					<li
						class="absolute"
						style:left="{spot.x}px"
						style:top="{spot.y}px"
						style:width="{spot.w}px"
						style:height="{spot.h}px"
					>
						{@render node(cardOf.get(n.repo)!, true)}
					</li>
				{/each}
			</ul>
		</div>
	{:else}
		<ul aria-label="Repos" class="flex flex-wrap items-start gap-3 p-1">
			{#each cards as c (c.repo)}
				<li
					class="shrink-0"
					style:width="{size.w}px"
					style:height={compact ? `${size.h}px` : undefined}
				>
					{@render node(c, compact)}
				</li>
			{/each}
		</ul>
	{/if}
</div>
