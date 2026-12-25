<script lang="ts">
	import { untrack } from 'svelte';
	import { LoaderCircle } from 'lucide-svelte';
	import { browser } from '$app/environment';
	import { page } from '$app/stores';
	import StageBoard, { type BoardRow } from '$lib/components/works/StageBoard.svelte';
	import WorkRowHead from '$lib/components/works/WorkRowHead.svelte';
	import EmptyState from '$lib/components/ui/EmptyState.svelte';
	import { getWorksCtx } from '$lib/utils/works-context';
	import { readSeen } from '$lib/utils/works-seen';
	import { workWaits } from '$lib/utils/works-plan';
	import { needItems } from '$lib/utils/works-view';

	const ctx = getWorksCtx();

	const showClosed = $derived($page.url.searchParams.get('closed') === '1');
	let closedPending = $state(false);
	let closedFailed = $state(false);

	async function loadClosed() {
		if (closedPending) return;
		closedPending = true;
		closedFailed = false;
		try {
			await ctx.loadClosed();
			closedFailed = !ctx.hasClosed;
		} finally {
			closedPending = false;
		}
	}

	$effect(() => {
		if (!showClosed) return;
		untrack(() => {
			if (!ctx.hasClosed) void loadClosed();
		});
	});

	const works = $derived(ctx.res?.works ?? []);
	const open = $derived(works.filter((w) => !w.closed));
	const shown = $derived(showClosed ? [...open, ...works.filter((w) => w.closed)] : open);
	// The table is the page; what needs you sits in each Work's row
	const waiting = $derived(open.filter((w) => workWaits(w, needItems(w)).length).length);
	const rows = $derived<BoardRow[]>(
		shown.map((work) => ({
			id: work.key,
			work,
			tickets: work.tickets,
			name: [work.key, work.title].filter(Boolean).join(' '),
			dimmed: !!work.closed
		}))
	);
</script>

{#snippet head(row: BoardRow)}
	<WorkRowHead
		work={row.work}
		joined={ctx.joined}
		now={ctx.now}
		seen={browser ? readSeen(row.work.key) : ''}
	/>
{/snippet}

<div class="space-y-6">
	<div class="flex flex-wrap items-start justify-between gap-x-4 gap-y-3">
		<div>
			<h1 class="text-2xl font-semibold text-[var(--text-primary)]">All work</h1>
			{#if ctx.status === 'ready'}
				<p class="mt-1 text-sm text-[var(--text-secondary)]">
					{open.length}
					{open.length === 1 ? 'Work' : 'Works'} open{waiting
						? `, ${waiting} ${waiting === 1 ? 'needs' : 'need'} you`
						: ''}
				</p>
			{/if}
		</div>
		<div
			class="flex flex-wrap items-center gap-x-3 gap-y-2 text-xs text-[var(--text-secondary)]"
		>
			<a
				href={showClosed ? '/works' : '/works?closed=1'}
				aria-busy={closedPending}
				data-sveltekit-replacestate
				data-sveltekit-noscroll
				data-sveltekit-keepfocus
				class="inline-flex min-h-11 items-center gap-1.5 rounded-md border border-[var(--border)] px-3 hover:text-[var(--text-primary)]"
			>
				{#if closedPending}
					<LoaderCircle size={13} class="animate-spin" aria-hidden="true" />
				{/if}
				{showClosed ? 'Hide closed' : 'Show closed'}
			</a>
			{#if showClosed && closedFailed && !ctx.hasClosed}
				<span role="status" class="text-[var(--error)]">Could not load closed Works</span>
			{/if}
		</div>
	</div>

	{#if ctx.status === 'loading'}
		<div
			class="animate-pulse overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--bg-base)]"
			role="status"
			aria-busy="true"
			aria-label="Loading Works"
		>
			<div
				data-skeleton-head
				class="h-9 border-b border-[var(--border)] bg-[var(--bg-muted)]"
			></div>
			{#each [0, 1, 2] as i (i)}
				<div
					data-skeleton-row
					class="h-24 border-b border-[var(--border)] bg-[var(--bg-subtle)] last:border-b-0"
				></div>
			{/each}
		</div>
	{:else if ctx.status === 'down'}
		<EmptyState
			title="Could not load Works"
			description="Karma's API did not answer. Check that it is running, then refresh."
		/>
	{:else if shown.length === 0}
		<EmptyState
			title={showClosed && ctx.hasClosed ? 'No Works yet' : 'No open Works'}
			description="local-agent records a Work with `local-agent work sync`; it shows here once recorded."
		/>
	{:else}
		<StageBoard
			{rows}
			{head}
			chip="repo"
			now={ctx.now}
			caption="Every open Work, and how far each ticket has got"
		/>
	{/if}
</div>
