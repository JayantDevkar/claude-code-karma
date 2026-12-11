<script lang="ts">
	import { tick, untrack } from 'svelte';
	import { ArrowLeft, TriangleAlert } from 'lucide-svelte';
	import { afterNavigate } from '$app/navigation';
	import { page } from '$app/stores';
	import DecisionList from '$lib/components/works/DecisionList.svelte';
	import DevLog from '$lib/components/works/DevLog.svelte';
	import NeedsYou from '$lib/components/works/NeedsYou.svelte';
	import SessionStrip from '$lib/components/works/SessionStrip.svelte';
	import StageBoard, { type BoardRow } from '$lib/components/works/StageBoard.svelte';
	import StateChip from '$lib/components/works/StateChip.svelte';
	import StepList from '$lib/components/works/StepList.svelte';
	import WorkBrief from '$lib/components/works/WorkBrief.svelte';
	import WorkGate from '$lib/components/works/WorkGate.svelte';
	import WorkMap from '$lib/components/works/WorkMap.svelte';
	import { isOneRepo } from '$lib/utils/works-chain';
	import { getWorksCtx } from '$lib/utils/works-context';
	import { markSeen } from '$lib/utils/works-seen';
	import {
		allNeeds,
		handoffs,
		leadName,
		nextUnknown,
		repoHref,
		workHref,
		workRepos
	} from '$lib/utils/works-view';

	let { children } = $props();

	const ctx = getWorksCtx();

	const params = $derived($page.params as Record<string, string | undefined>);
	const key = $derived(params.key ?? '');
	const repo = $derived(params.repo);
	const panelOpen = $derived(!!repo);
	const work = $derived(ctx.status === 'ready' ? ctx.find(key) : null);

	let closedPending = $state(false);
	/** The key for which loading closed Works failed */
	let failedFor = $state<string | null>(null);
	let panel = $state<HTMLElement | null>(null);

	async function loadClosed(forKey: string) {
		closedPending = true;
		try {
			await ctx.loadClosed();
			if (!ctx.hasClosed) failedFor = forKey;
		} finally {
			closedPending = false;
		}
	}

	$effect(() => {
		// closedPending is read here so a load that settles runs this again for the key now open
		if (ctx.status !== 'ready' || work || ctx.hasClosed || closedPending) return;
		const wanted = key;
		untrack(() => {
			if (failedFor !== wanted) void loadClosed(wanted);
		});
	});

	const gate = $derived.by((): 'loading' | 'down' | 'missing' | 'ok' => {
		const status = ctx.status;
		if (status !== 'ready') return status;
		if (work) return 'ok';
		if (ctx.hasClosed) return 'missing';
		return failedFor === key ? 'down' : 'loading';
	});

	// A boolean, so a poll that brings a new copy of the Work does not mark it again
	const found = $derived(!!work);

	$effect(() => {
		if (found) markSeen(key, new Date().toISOString());
	});

	type Params = Record<string, string | undefined>;

	afterNavigate(async ({ from, to }) => {
		const next = (to?.params ?? {}) as Params;
		if (!from || !next.repo) return;
		const before = (from.params ?? {}) as Params;
		if (before.key === next.key && before.repo === next.repo && before.ticket === next.ticket)
			return;
		await tick();
		if (!panel) return;
		panel.scrollTop = 0;
		if (!window.matchMedia('(min-width: 1000px)').matches) window.scrollTo(0, 0);
		const heading = panel.querySelector<HTMLElement>('h1, h2');
		if (!heading) return;
		if (!heading.hasAttribute('tabindex')) heading.tabIndex = -1;
		heading.focus({ preventScroll: true });
	});

	const safeUrl = $derived(!!work && /^https?:\/\//.test(work.url));
	const needs = $derived(work ? allNeeds([work]) : []);
	const unknownNext = $derived(!!work && nextUnknown(work));
	const devLog = $derived(work ? work.dev_log.map((e) => ({ ...e, work: work.key })) : []);
	const hands = $derived(work ? handoffs(work) : []);

	/** " · idle · 1 of 2 tasks answered", for the lead line */
	const leadTail = $derived.by(() => {
		if (!work) return '';
		const sent = work.peers.reduce((n, p) => n + p.tasks, 0);
		const answered = work.peers.reduce((n, p) => n + p.answered, 0);
		const tasks = sent
			? `${answered} of ${sent} ${sent === 1 ? 'task' : 'tasks'} answered`
			: '';
		return [work.lead_state, tasks]
			.filter(Boolean)
			.map((part) => ` · ${part}`)
			.join('');
	});

	const leadNote = $derived(
		work && !work.closed && work.lead_reads_decisions === false
			? ' · its decisions are not read until it is named'
			: ''
	);
	const lead = $derived(work ? leadName(work) : '');

	const boardRows = $derived<BoardRow[]>(
		work
			? workRepos(work).map((name) => ({
					id: name,
					name,
					work,
					tickets: work.tickets.filter((t) => t.repo === name),
					more: repoHref(work, name)
				}))
			: []
	);
	const eachTicket = $derived(!!work && !panelOpen && isOneRepo(work) && work.tickets.length > 0);
</script>

{#snippet boardHead(row: BoardRow)}
	<a
		href={repoHref(row.work, row.id)}
		data-board-repo={row.id}
		data-opener="board:{row.id}"
		data-sveltekit-noscroll
		class="inline-flex min-h-11 min-w-0 items-center text-sm font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere] hover:underline"
		>{row.name}</a
	>
{/snippet}

<WorkGate status={gate} workKey={key}>
	{#if work}
		<div
			class={panelOpen
				? 'grid items-start gap-6 min-[1000px]:grid-cols-[minmax(0,1fr)_min(520px,45vw)]'
				: ''}
		>
			<div class="min-w-0 space-y-6 {panelOpen ? 'max-[1000px]:hidden' : ''}">
				<header class="space-y-1.5">
					<div class="flex flex-wrap items-baseline gap-x-3 gap-y-1">
						<h1
							class="text-2xl font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]"
						>
							{#if safeUrl}
								<a
									href={work.url}
									target="_blank"
									rel="noopener noreferrer"
									class="font-mono font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:underline"
									>{work.key}</a
								>
							{:else}
								<span class="font-mono font-medium text-[var(--text-secondary)]"
									>{work.key}</span
								>
							{/if}
							{work.title}
						</h1>
						{#if work.closed}
							<StateChip tone="idle" label="Closed {work.closed}" />
						{/if}
					</div>
					<p class="text-sm text-[var(--text-secondary)] [overflow-wrap:anywhere]">
						{#if lead}
							Led by {#if work.lead_session_ref}<a
									href="/s/{encodeURIComponent(work.lead_session)}"
									class="font-medium text-[var(--text-primary)] hover:underline"
									>{lead}</a
								>{:else}<span class="font-medium text-[var(--text-primary)]"
									>{lead}</span
								>{/if}{leadTail}{leadNote}
						{:else}
							No lead recorded{leadTail}{leadNote}
						{/if}
					</p>
					{#if work.read === 'kept'}
						<SessionStrip {work} />
					{/if}
					{#if work.problems.length}
						<ul class="space-y-1">
							{#each work.problems as problem, i (i)}
								<li
									class="flex items-start gap-1.5 text-xs text-[var(--warning)] [overflow-wrap:anywhere]"
								>
									<TriangleAlert
										size={13}
										class="mt-0.5 shrink-0"
										aria-hidden="true"
									/>
									<span>{problem}</span>
								</li>
							{/each}
						</ul>
					{/if}
				</header>

				<WorkBrief {work} now={ctx.now} />

				{#if boardRows.length}
					<section
						aria-labelledby="work-board-heading"
						class="space-y-2"
						data-sveltekit-noscroll
					>
						<h2
							id="work-board-heading"
							class="text-base font-semibold text-[var(--text-primary)]"
						>
							How far each ticket has got
						</h2>
						{#if work.read === 'none'}
							<p class="text-sm text-[var(--text-muted)]">Stages not read</p>
						{:else}
							<StageBoard
								rows={boardRows}
								head={boardHead}
								chip={panelOpen ? 'key' : 'title'}
								now={ctx.now}
								caption="How far each ticket has got"
							/>
						{/if}
					</section>
				{/if}

				<section aria-labelledby="work-map-heading" class="space-y-2">
					<h2
						id="work-map-heading"
						class="text-base font-semibold text-[var(--text-primary)]"
					>
						{eachTicket ? 'Each ticket' : "Each repo's part"}
					</h2>
					<WorkMap
						{work}
						joined={ctx.joined}
						activeRepo={repo}
						compact={panelOpen}
						now={ctx.now}
					/>
				</section>

				<div class="@container">
					<div class="grid items-start gap-6 @min-[720px]:grid-cols-2">
						<div class="min-w-0 space-y-4" data-sveltekit-noscroll>
							<NeedsYou
								items={needs}
								scopeLabel="this Work"
								now={ctx.now}
								nextKnown={unknownNext ? false : undefined}
								here={workHref(work)}
							/>
							<DevLog entries={devLog} now={ctx.now} />
						</div>
						<div class="min-w-0 space-y-6">
							<section aria-labelledby="work-handoffs-heading" class="space-y-1">
								<h2
									id="work-handoffs-heading"
									class="text-base font-semibold text-[var(--text-primary)]"
								>
									Where one repo's change forces another's
								</h2>
								{#if hands.length}
									<StepList
										steps={hands}
										now={ctx.now}
										numbered
										closed={!!work.closed}
									/>
								{:else}
									<p class="text-sm text-[var(--text-muted)]">
										None recorded yet
									</p>
								{/if}
							</section>
							<section aria-labelledby="work-decisions-heading" class="space-y-1">
								<h2
									id="work-decisions-heading"
									class="text-base font-semibold text-[var(--text-primary)]"
								>
									Decisions
								</h2>
								{#if work.decisions.length}
									<DecisionList
										decisions={work.decisions}
										all={work.decisions}
										now={ctx.now}
									/>
								{:else}
									<p class="text-sm text-[var(--text-muted)]">
										None recorded yet
									</p>
								{/if}
							</section>
						</div>
					</div>
				</div>
			</div>

			{#if panelOpen}
				<aside
					data-works-panel
					bind:this={panel}
					aria-label="{[repo, params.ticket].filter(Boolean).join(' · ')} in {work.key}"
					class="min-w-0 rounded-lg border border-[var(--border)] bg-[var(--bg-base)] p-4 min-[1000px]:sticky min-[1000px]:top-[72px] min-[1000px]:max-h-[calc(100vh_-_72px_-_44px_-_var(--spacing-5)_-_var(--spacing-3))] min-[1000px]:overflow-y-auto"
				>
					<a
						href={workHref(work)}
						data-sveltekit-noscroll
						class="mb-3 inline-flex min-h-11 items-center gap-1.5 text-sm text-[var(--text-secondary)] hover:text-[var(--text-primary)] min-[1000px]:hidden"
					>
						<ArrowLeft size={14} aria-hidden="true" />
						Back to {work.key}
					</a>
					{@render children()}
				</aside>
			{/if}
		</div>
	{/if}
</WorkGate>
