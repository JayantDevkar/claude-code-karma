<script lang="ts">
	import type { Work } from '$lib/api-types';
	import { mapLayout } from '$lib/utils/works-map';
	import {
		needItems,
		repoHref,
		repoTone,
		stepStatus,
		workRepos,
		type ViewTone
	} from '$lib/utils/works-view';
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

	const SIZES = {
		full: { w: 210, h: 112, colGap: 93, rowGap: 40, reach: 18, r: 10 },
		compact: { w: 132, h: 56, colGap: 24, rowGap: 40, reach: 16, r: 8 }
	};
	const GUTTER = 28;
	const PAD = 4;
	const DROP = 14;
	const BACK_DEPTH = 24;
	const BACK_STEP = 18;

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
	}

	type Point = [number, number];

	const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;

	function card(repo: string): Card {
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
			href: repoHref(work, repo)
		};
	}

	function at([p0, p1, p2, p3]: Point[], t: number): Point {
		const u = 1 - t;
		const k = [u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t];
		return [0, 1].map(
			(i) => k[0] * p0[i] + k[1] * p1[i] + k[2] * p2[i] + k[3] * p3[i]
		) as Point;
	}

	const path = ([p0, p1, p2, p3]: Point[]) =>
		`M ${p0[0]} ${p0[1]} C ${p1[0]} ${p1[1]}, ${p2[0]} ${p2[1]}, ${p3[0]} ${p3[1]}`;

	const layout = $derived(mapLayout(work));
	const size = $derived(compact ? SIZES.compact : SIZES.full);
	const cards = $derived(workRepos(work).map(card));
	const cardOf = $derived(new Map(cards.map((c) => [c.repo, c])));

	const drawing = $derived.by(() => {
		if (!layout) return null;
		const { w, h, colGap, rowGap, reach } = size;
		const left = (col: number) => GUTTER + col * (w + colGap);
		const top = (row: number) => PAD + row * (h + rowGap);
		const where = new Map(layout.nodes.map((n) => [n.repo, { x: left(n.col), y: top(n.row) }]));
		const gridBottom = top(layout.rows - 1) + h;
		const lowest = new Map<number, number>();
		for (const n of layout.nodes) lowest.set(n.col, Math.max(lowest.get(n.col) ?? 0, n.row));
		const lowestRepos = new Set(
			layout.nodes.filter((n) => lowest.get(n.col) === n.row).map((n) => n.repo)
		);

		/** Where a back route leaves a node: its bottom, or through its gutter when a node sits below */
		const leg = (repo: string): Point[] => {
			const { x, y } = where.get(repo)!;
			if (lowestRepos.has(repo)) return [[x + w / 2, y + h]];
			return [
				[x, y + h / 2 + DROP],
				[x - reach, y + h / 2 + DROP]
			];
		};

		const flows = layout.flows.map((f) => {
			const a = where.get(f.from)!;
			const b = where.get(f.to)!;
			const [x1, y1, x2, y2] = [a.x + w, a.y + h / 2, b.x - 1, b.y + h / 2];
			const mid = (x1 + x2) / 2;
			return {
				d: path([
					[x1, y1],
					[mid, y1],
					[mid, y2],
					[x2, y2]
				]),
				head: `M ${x2 - 7} ${y2 - 4} L ${x2} ${y2} L ${x2 - 7} ${y2 + 4} Z`,
				label: f.label,
				lx: mid,
				ly: (y1 + y2) / 2
			};
		});

		const steps = new Map(work.steps.map((s) => [s.id, s]));
		const repeats = new Map<string, number>();
		let backs = 0;
		const routes = layout.routes.map((r) => {
			const a = where.get(r.from)!;
			const b = where.get(r.to)!;
			const step = steps.get(r.id);
			const open = !step || stepStatus(step).tone === 'open';
			const pair = `${r.shape} ${r.from} ${r.to}`;
			const k = repeats.get(pair) ?? 0;
			repeats.set(pair, k + 1);
			const t = Math.min(0.5 + k * 0.18, 0.86);
			if (r.shape === 'back') {
				const low = gridBottom + BACK_DEPTH + backs++ * BACK_STEP;
				const out = leg(r.from);
				const back = leg(r.to).reverse();
				const [sx, tx] = [out[out.length - 1][0], back[0][0]];
				const line: Point[] = [...out, [sx, low], [tx, low], ...back];
				const d = `M ${line.map((p) => p.join(' ')).join(' L ')}`;
				return { n: r.n, open, d, mark: [(sx + tx) / 2, low] as Point };
			}
			let curve: Point[];
			if (r.shape === 'forward') {
				const [x1, y1, x2, y2] = [a.x + w, a.y + h / 2 + DROP, b.x, b.y + h / 2 + DROP];
				const mid = (x1 + x2) / 2;
				curve = [
					[x1, y1],
					[mid, y1],
					[mid, y2],
					[x2, y2]
				];
			} else {
				const [x, y1, y2] = [a.x, a.y + h / 2 + DROP, b.y + h / 2 + DROP];
				const out = x - (reach * 4) / 3;
				curve = [
					[x, y1],
					[out, y1],
					[out, y2],
					[x, y2]
				];
			}
			return { n: r.n, open, d: path(curve), mark: at(curve, t) };
		});

		const width = left(layout.cols - 1) + w + PAD;
		const bottom = backs
			? gridBottom + BACK_DEPTH + (backs - 1) * BACK_STEP + size.r
			: gridBottom;
		return { flows, routes, where, width, height: bottom + PAD };
	});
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
			: 'px-3 py-2'}"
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
					<path d={f.d} fill="none" stroke-width="1.5" style:stroke="var(--text-faint)" />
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
			{#if !compact}
				{#each drawing.flows as f, i (i)}
					<span
						aria-hidden="true"
						class="pointer-events-none absolute -translate-x-1/2 -translate-y-full pb-1 text-center text-[11px] leading-tight text-[var(--text-muted)] [overflow-wrap:anywhere]"
						style:left="{f.lx}px"
						style:top="{f.ly}px"
						style:width="{size.colGap - 6}px">{f.label}</span
					>
				{/each}
			{/if}
			<ul aria-label="Repos">
				{#each layout.nodes as n (n.repo)}
					{@const spot = drawing.where.get(n.repo)!}
					<li
						class="absolute"
						style:left="{spot.x}px"
						style:top="{spot.y}px"
						style:width="{size.w}px"
						style:height="{size.h}px"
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
