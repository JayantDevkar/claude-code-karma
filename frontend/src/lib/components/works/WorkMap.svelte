<script lang="ts">
	import type { Work, WorkCommit } from '$lib/api-types';
	import { boxPlan, credit, isOneRepo, type BoxPlan } from '$lib/utils/works-chain';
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
		hasActionSteps,
		repoHref,
		repoState,
		workRepos,
		type ViewTone
	} from '$lib/utils/works-view';
	import CreditLine from './CreditLine.svelte';
	import RepoHead from './RepoHead.svelte';
	import RepoMark from './RepoMark.svelte';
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

	interface Card {
		repo: string;
		part: string;
		tone: ViewTone;
		label: string;
		href: string;
		/** What the repo feeds, at most two lines; the full text is in each title */
		feeds: { text: string; title: string }[];
		plan: BoxPlan;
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
		return {
			repo,
			part: work.parts.find((p) => p.repo === repo)?.part ?? '',
			...repoState(work, repo),
			href: repoHref(work, repo),
			feeds: feeds(repo, known),
			plan: boxPlan(work, repo)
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
	/** A one-repo Work with tickets draws all of them under the repo's heading */
	const single = $derived.by(() => {
		if (compact || !isOneRepo(work)) return null;
		const plan = boxPlan(work, cards[0].repo, Infinity);
		return plan.shown.length ? { card: cards[0], plan } : null;
	});
	const noSteps = $derived(!work.closed && !hasActionSteps(work));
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
			<RepoHead {work} repo={c.repo} {joined} {active} />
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
						{@render repoLines(c.plan)}
					</div>
				</div>
			{/if}
		</div>
	{/if}
{/snippet}

{#snippet repoLines(plan: BoxPlan)}
	{#if plan.repoLast}
		{@const last = plan.repoLast}
		<div data-repo-last class="grid grid-cols-[62px_minmax(0,1fr)] gap-1.5">
			<span class="text-[var(--text-muted)]">Last done</span>
			<span class="block min-w-0">
				<span class="block truncate text-[var(--text-primary)]" title={last.subject}
					>{last.subject}</span
				>
				<span data-credit class="block h-9 overflow-hidden" title={creditText(last)}>
					<CreditLine {work} commit={last} {now} plain />
				</span>
			</span>
		</div>
	{/if}
	{#if plan.repoNext}
		<div data-repo-next class="grid grid-cols-[62px_minmax(0,1fr)] gap-1.5">
			<span class="text-[var(--text-muted)]">Next</span>
			<span
				class="block min-w-0 truncate text-[var(--text-primary)]"
				title={plan.repoNext.text}>{plan.repoNext.text}</span
			>
		</div>
	{/if}
{/snippet}

<div data-map-box data-compact={compact ? 'true' : 'false'} class="overflow-x-auto">
	{#if single}
		{@const c = single.card}
		<div class="space-y-3 p-1">
			<div class="min-w-0 space-y-0.5">
				<RepoHead {work} repo={c.repo} {joined} active={c.repo === activeRepo} heading />
				<p class="text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]">
					{c.part || 'No part recorded yet'}
				</p>
				{#if single.plan.repoLast || single.plan.repoNext}
					<div class="grid max-w-xl gap-1.5 pt-1.5 text-xs leading-[18px]">
						{@render repoLines(single.plan)}
					</div>
				{/if}
			</div>
			<ul
				aria-label="Tickets in {c.repo}"
				class="grid grid-cols-[repeat(auto-fill,minmax(min(100%,240px),1fr))] items-start gap-3"
			>
				{#each single.plan.shown as ticket (ticket.key)}
					<li class="min-w-0">
						<div
							data-box-ticket={ticket.key}
							class="rounded-xl border border-[var(--border-hover)] bg-[var(--bg-base)] px-3 py-2"
						>
							<TicketBlock {work} {ticket} {now} title />
						</div>
					</li>
				{/each}
			</ul>
		</div>
	{:else if drawing && layout}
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
{#if noSteps}
	<p data-no-steps class="text-xs text-[var(--text-muted)]">
		Next steps are not recorded for this Work
	</p>
{/if}
