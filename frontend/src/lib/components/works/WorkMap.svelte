<script lang="ts">
	import type { Work } from '$lib/api-types';
	import { mapLayout } from '$lib/utils/works-map';
	import { COMPACT, FULL, mapGeometry } from '$lib/utils/works-map-geometry';
	import { needItems, repoHref, repoTone, workRepos, type ViewTone } from '$lib/utils/works-view';
	import RepoMark from './RepoMark.svelte';
	import StateChip from './StateChip.svelte';

	interface Props {
		work: Work;
		joined: boolean;
		/** The repo whose panel is open */
		activeRepo?: string;
		/** Small nodes, for when a panel takes half the width */
		compact?: boolean;
	}

	let { work, joined, activeRepo, compact = false }: Props = $props();

	const WORDS: Record<ViewTone, string> = {
		needs: 'Needs you',
		working: 'Working',
		waiting: 'Waiting',
		idle: 'Idle',
		open: 'Not confirmed'
	};

	interface Card {
		repo: string;
		part: string;
		tone: ViewTone;
		label: string;
		needs: number;
		counts: string;
		href: string;
		/** What the repo feeds, at most two lines; the full text is in each title */
		feeds: { text: string; title: string }[];
	}

	const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;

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
		const prs = new Set<string>();
		for (const ticket of work.tickets) {
			for (const branch of ticket.branches) {
				if (branch.pr && (branch.repo || ticket.repo) === repo) prs.add(branch.pr);
			}
		}
		const tickets = work.tickets.filter((t) => t.repo === repo).length;
		const tone = repoTone(work, repo);
		return {
			repo,
			part: work.parts.find((p) => p.repo === repo)?.part ?? '',
			tone,
			label: work.closed ? 'Closed' : WORDS[tone],
			needs: needItems(work, { repo }).length,
			counts: `${plural(tickets, 'ticket')} · ${joined ? plural(prs.size, 'PR') : 'PRs not read'}`,
			href: repoHref(work, repo),
			feeds: feeds(repo, known)
		};
	}

	const layout = $derived(mapLayout(work));
	const size = $derived(compact ? COMPACT : FULL);
	const cards = $derived.by(() => {
		const known = new Set(workRepos(work));
		return [...known].map((repo) => card(repo, known));
	});
	const cardOf = $derived(new Map(cards.map((c) => [c.repo, c])));
	const drawing = $derived(layout ? mapGeometry(work, layout, size) : null);
</script>

{#snippet node(c: Card)}
	{@const active = c.repo === activeRepo}
	<a
		href={c.href}
		data-repo={c.repo}
		data-sveltekit-noscroll
		aria-current={active ? 'true' : undefined}
		class="flex h-full w-full flex-col overflow-hidden rounded-xl border bg-[var(--bg-base)] hover:bg-[var(--bg-subtle)] {active
			? 'border-[var(--text-primary)] shadow-[0_0_0_1px_var(--text-primary)]'
			: 'border-[var(--border-hover)] hover:border-[var(--text-faint)]'} {compact
			? 'justify-center px-2.5'
			: 'px-3 py-1.5'}"
	>
		{#if compact}
			<span class="flex min-w-0 items-center gap-2">
				<RepoMark tone={c.tone} repo={c.repo} />
				<span
					aria-hidden="true"
					class="truncate text-sm font-semibold text-[var(--text-primary)]"
					title={c.repo}>{c.repo}</span
				>
			</span>
		{:else}
			<span class="flex min-w-0 items-center justify-between gap-2">
				<span
					class="truncate text-sm font-semibold text-[var(--text-primary)]"
					title={c.repo}>{c.repo}</span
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
			</span>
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
			<span
				class="mt-auto truncate text-[11px] leading-4 text-[var(--text-muted)]"
				title={c.counts}>{c.counts}</span
			>
			<span class="flex shrink-0"><StateChip tone={c.tone} label={c.label} /></span>
		{/if}
	</a>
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
						style:stroke="var(--text-faint)"
					/>
					<path d={f.head} style:fill="var(--text-faint)" />
				{/each}
				{#each drawing.routes as r (r.n)}
					<path
						data-route={r.n}
						d={r.d}
						fill="none"
						stroke-width="1.5"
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
						{@render node(cardOf.get(n.repo)!)}
					</li>
				{/each}
			</ul>
		</div>
	{:else}
		<ul aria-label="Repos" class="flex flex-wrap gap-3 p-1">
			{#each cards as c (c.repo)}
				<li class="shrink-0" style:width="{size.w}px" style:height="{size.h}px">
					{@render node(c)}
				</li>
			{/each}
		</ul>
	{/if}
</div>
