<script lang="ts">
	import { untrack } from 'svelte';
	import { LoaderCircle, RefreshCw } from 'lucide-svelte';
	import { browser } from '$app/environment';
	import { page } from '$app/stores';
	import DevLog from '$lib/components/works/DevLog.svelte';
	import NeedsYou from '$lib/components/works/NeedsYou.svelte';
	import WorkRow from '$lib/components/works/WorkRow.svelte';
	import EmptyState from '$lib/components/ui/EmptyState.svelte';
	import { getWorksCtx } from '$lib/utils/works-context';
	import { readSeen } from '$lib/utils/works-seen';
	import { ago, allNeeds, hasActionSteps } from '$lib/utils/works-view';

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
	const needs = $derived(allNeeds(open));
	const unknownFor = $derived(
		open.filter((w) => hasActionSteps(w) && !w.next_known).map((w) => w.key)
	);
	const devLog = $derived(open.flatMap((w) => w.dev_log.map((e) => ({ ...e, work: w.key }))));
	const readAgo = $derived(ctx.res ? ago(ctx.res.fetched_at, ctx.now) : '');
</script>

<div class="space-y-6">
	<div class="flex flex-wrap items-start justify-between gap-x-4 gap-y-3">
		<div>
			<h1 class="text-2xl font-semibold text-[var(--text-primary)]">All work</h1>
			{#if ctx.status === 'ready'}
				<p class="mt-1 text-sm text-[var(--text-secondary)]">
					{open.length}
					{open.length === 1 ? 'Work' : 'Works'} open · {needs.length}
					{needs.length === 1 ? 'thing waits' : 'things wait'} on you
				</p>
			{/if}
		</div>
		<div
			class="flex flex-wrap items-center gap-x-3 gap-y-2 text-xs text-[var(--text-secondary)]"
		>
			{#if readAgo}
				<span>Read {readAgo}</span>
			{/if}
			<button
				type="button"
				onclick={() => ctx.refresh()}
				disabled={ctx.refreshing}
				class="inline-flex min-h-11 items-center gap-1.5 rounded-md border border-[var(--border)] px-3 hover:text-[var(--text-primary)] disabled:opacity-60"
				title="Ask local-agent again for branches, PRs and peer states"
			>
				<RefreshCw
					size={13}
					class={ctx.refreshing ? 'animate-spin' : ''}
					aria-hidden="true"
				/>
				Refresh
			</button>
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
		<div class="space-y-4" role="status" aria-busy="true" aria-label="Loading Works">
			{#each [0, 1] as i (i)}
				<div
					class="h-32 animate-pulse rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)]"
				></div>
			{/each}
		</div>
	{:else if ctx.status === 'down'}
		<EmptyState
			title="Could not load Works"
			description="Karma's API did not answer. Check that it is running, then refresh."
		/>
	{:else}
		<NeedsYou items={needs} scopeLabel="all Works" now={ctx.now} {unknownFor} />
		<DevLog entries={devLog} now={ctx.now} />
		{#if shown.length === 0}
			<EmptyState
				title={showClosed && ctx.hasClosed ? 'No Works yet' : 'No open Works'}
				description="local-agent records a Work with `local-agent work sync`; it shows here once recorded."
			/>
		{:else}
			<section aria-labelledby="works-heading" class="space-y-3">
				<h2 id="works-heading" class="text-base font-semibold text-[var(--text-primary)]">
					Works
				</h2>
				<ul class="space-y-3">
					{#each shown as work (work.key)}
						<li>
							<WorkRow
								{work}
								joined={ctx.joined}
								now={ctx.now}
								seen={browser ? readSeen(work.key) : ''}
							/>
						</li>
					{/each}
				</ul>
			</section>
		{/if}
	{/if}
</div>
