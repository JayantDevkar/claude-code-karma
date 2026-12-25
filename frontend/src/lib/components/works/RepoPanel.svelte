<script lang="ts">
	import {
		ArrowRightLeft,
		ChevronRight,
		GitMerge,
		GitPullRequest,
		GitPullRequestClosed
	} from 'lucide-svelte';
	import type { Work, WorkTicket } from '$lib/api-types';
	import { exchangeTime } from '$lib/utils/works';
	import {
		railStops,
		repoWorkers,
		STAGE_LABEL,
		stageDate,
		ticketColumn
	} from '$lib/utils/works-chain';
	import type { RepoWorker } from '$lib/utils/works-chain';
	import {
		age,
		ago,
		handoffs,
		isSettled,
		latestFirst,
		latestTask,
		needItems,
		nextUnknown,
		ownerWords,
		peerState,
		stepStatus,
		repoHref,
		workRepos
	} from '$lib/utils/works-view';
	import DecisionList from './DecisionList.svelte';
	import NeedsYou from './NeedsYou.svelte';
	import StateChip from './StateChip.svelte';
	import StepList from './StepList.svelte';
	import TaskDigest from './TaskDigest.svelte';
	import { shortName } from './WorkLineMap.svelte';

	interface Props {
		work: Work;
		repo: string;
		/** local-agent joined the record; without it branches and PRs were not read */
		joined: boolean;
		now: number;
	}

	let { work, repo, joined, now }: Props = $props();

	const known = $derived(workRepos(work).includes(repo));
	const part = $derived(work.parts.find((p) => p.repo === repo)?.part.trim() ?? '');
	const needs = $derived(needItems(work, { repo }));
	const next = $derived(
		work.steps
			.filter((s) => s.repo === repo && s.kind !== 'check' && !isSettled(s))
			.sort((a, b) => Number(b.ready) - Number(a.ready))
	);
	const tickets = $derived(work.tickets.filter((t) => t.repo === repo));
	const latest = $derived(latestTask(work, repo));
	const loose = $derived(
		latestFirst(work.tasks.filter((t) => t.repo === repo && !t.ticket)).filter(
			(t) => t !== latest
		)
	);
	const hands = $derived(handoffs(work).filter((s) => s.repo === repo || s.to_repo === repo));
	// In a one-repo Work a decision that names no repo was made in that repo
	const onlyRepo = $derived(workRepos(work).length === 1);
	const decisions = $derived(
		work.decisions.filter((d) => d.repo === repo || (onlyRepo && !d.repo))
	);
	const peers = $derived(work.peers.filter((p) => p.repo === repo));
	// the live agents are drawn from `peers`; the rest of who worked here follow them
	const others = $derived(repoWorkers(work, repo).filter((w) => !w.agent));
	const dropped = $derived(work.dropped.filter((d) => d.repo === repo));

	// One section at a time; each tab says how much is behind it
	const tabs = $derived([
		{ id: 'tickets', label: 'Tickets', n: tickets.length },
		{ id: 'tasks', label: 'Tasks', n: (latest ? 1 : 0) + loose.length },
		{ id: 'decisions', label: 'Decisions', n: decisions.length + hands.length },
		{ id: 'people', label: 'People', n: peers.length + others.length }
	]);
	let tab = $state('tickets');

	/** The ticket's PR, the way GitHub names its state */
	function pr(t: WorkTicket) {
		const text = t.branches.find((b) => b.pr)?.pr ?? '';
		if (!text) return null;
		const num = text.match(/#\d+/)?.[0] ?? '';
		if (/merged/i.test(text))
			return { word: 'Merged', num, icon: GitMerge, tone: 'text-[var(--accent)]' };
		if (/closed/i.test(text))
			return {
				word: 'Closed',
				num,
				icon: GitPullRequestClosed,
				tone: 'text-[var(--text-secondary)]'
			};
		return { word: 'Open', num, icon: GitPullRequest, tone: 'text-[var(--success)]' };
	}

	/** How far, in a word: "on dev", "PR", "not started" */
	function stage(t: WorkTicket): string {
		const col = ticketColumn(work, t);
		if (col === null || col === 'unread') return 'not read';
		if (col === 'none') return 'not started';
		return (STAGE_LABEL as Record<string, string>)[col] ?? col;
	}

	/** What a session did here, as a short phrase */
	function workerLine(w: RepoWorker): string {
		const kept = work.read === 'kept';
		const parts = [
			kept && w.commits > 0 ? `${w.commits} commit${w.commits === 1 ? '' : 's'}` : '',
			w.timing > 0 ? 'credited by timing' : '',
			kept && stageDate(w.lastAt) ? `last on ${stageDate(w.lastAt)}` : '',
			w.replacedAt ? 'since replaced' : '',
			kept && !w.session ? "not in this Work's list" : ''
		].filter(Boolean);
		return parts.join(', ');
	}

	const label = 'text-[13px] text-[var(--text-secondary)]';
</script>

{#snippet empty(text: string)}
	<p class="py-2 text-sm text-[var(--text-secondary)]">{text}</p>
{/snippet}

{#snippet dots(t: WorkTicket)}
	{@const stops = railStops(t.stages)}
	{@const far = stops.findIndex((s) => s.furthest)}
	<span class="relative flex w-14 shrink-0 items-center justify-between" aria-hidden="true">
		<span class="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-[var(--border)]"></span>
		{#if far > 0}
			<span
				class="absolute top-1/2 left-0 h-px -translate-y-1/2 bg-[var(--text-primary)]"
				style="width: {(far / 3) * 100}%"
			></span>
		{/if}
		{#each stops as s, i (s.stage)}
			<span
				class="relative h-1.5 w-1.5 rounded-full {i <= far
					? 'bg-[var(--text-primary)]'
					: 'bg-[var(--border)]'}"
			></span>
		{/each}
	</span>
{/snippet}

{#if !known}
	<h2
		tabindex="-1"
		class="text-lg font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]"
	>
		{work.key} has no repo called {repo}
	</h2>
{:else}
	<div class="space-y-5">
		<header class="space-y-1.5">
			<h2
				tabindex="-1"
				class="font-mono text-xl font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere] focus:outline-none"
			>
				{repo}
			</h2>
			{#if part}
				<p
					class="line-clamp-3 text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]"
					title={part}
				>
					{part}
				</p>
			{:else}
				<p class={label}>No part recorded for this repo yet</p>
			{/if}
		</header>

		{#if needs.length}
			<div data-sveltekit-noscroll>
				<NeedsYou
					items={needs}
					scopeLabel={repo}
					{now}
					nextKnown={nextUnknown(work) ? false : undefined}
					expanded
					here={repoHref(work, repo)}
				/>
			</div>
		{/if}

		<div>
			<div
				role="tablist"
				aria-label={repo}
				class="flex gap-1 border-b border-[var(--border)]"
			>
				{#each tabs as t (t.id)}
					<button
						type="button"
						role="tab"
						aria-selected={tab === t.id}
						onclick={() => (tab = t.id)}
						class="-mb-px inline-flex min-h-10 items-center gap-1.5 border-b-2 px-2.5 text-sm {tab ===
						t.id
							? 'border-[var(--text-primary)] font-medium text-[var(--text-primary)]'
							: 'border-transparent text-[var(--text-secondary)] hover:text-[var(--text-primary)]'}"
					>
						{t.label}
						{#if t.n}<span
								class="rounded-full bg-[var(--bg-subtle)] px-1.5 text-xs text-[var(--text-secondary)] tabular-nums"
								>{t.n}</span
							>{/if}
					</button>
				{/each}
			</div>

			<div role="tabpanel" aria-label={tab} class="pt-3" data-sveltekit-noscroll>
				{#if tab === 'tickets'}
					{#if tickets.length}
						<ul
							class="divide-y divide-[var(--border)] overflow-hidden rounded-lg border border-[var(--border)]"
						>
							{#each tickets as t (t.key)}
								{@const p = pr(t)}
								<li>
									<a
										data-ticket
										href={repoHref(work, repo, t.key)}
										class="flex min-h-12 items-center gap-3 px-3.5 py-2 hover:bg-[var(--bg-subtle)]"
									>
										<span class="min-w-0 flex-1">
											<span
												class="block truncate text-sm font-medium text-[var(--text-primary)]"
												>{t.title || t.key}</span
											>
											<span
												class="mt-0.5 flex items-center gap-2 text-xs text-[var(--text-secondary)]"
											>
												<span data-ticket-key class="font-mono"
													>{t.key}</span
												>
												{#if p}
													<span
														class="inline-flex items-center gap-1 {p.tone}"
														><p.icon
															size={12}
															aria-hidden="true"
														/>{p.word}
														{p.num}</span
													>
												{/if}
											</span>
										</span>
										<span class="flex shrink-0 flex-col items-end gap-1">
											{@render dots(t)}
											<span class="text-xs text-[var(--text-secondary)]"
												>{stage(t)}</span
											>
										</span>
										<ChevronRight
											size={14}
											class="shrink-0 text-[var(--text-secondary)]"
											aria-hidden="true"
										/>
									</a>
								</li>
							{/each}
						</ul>
					{:else}
						{@render empty('No tickets in this repo')}
					{/if}
					{#if next.length}
						<div class="mt-5">
							<p class={label}>Next here</p>
							<StepList steps={next} {now} closed={!!work.closed} />
						</div>
					{/if}
					{#if dropped.length}
						<div class="mt-5">
							<p class={label}>No longer in this Work</p>
							<ul class="mt-1 space-y-1 text-sm">
								{#each dropped as d, i (i)}
									<li
										data-dropped={d.key}
										class="flex items-baseline gap-2 text-[var(--text-secondary)]"
									>
										<span class="font-mono text-xs">{d.key}</span>
										<span class="min-w-0 flex-1 truncate">{d.title}</span>
									</li>
								{/each}
							</ul>
						</div>
					{/if}
				{:else if tab === 'tasks'}
					{#if latest || loose.length}
						<ul class="divide-y divide-[var(--border)]">
							{#each latest ? [latest, ...loose] : loose as task (task.id)}
								<li class="py-4 first:pt-1">
									<TaskDigest {task} {work} {now} showTicket />
								</li>
							{/each}
						</ul>
					{:else}{@render empty('No task sent to this repo yet')}{/if}
				{:else if tab === 'decisions'}
					{#if decisions.length}
						<DecisionList
							{decisions}
							all={work.decisions}
							{now}
							limit={5}
							ticketHref={(key) => repoHref(work, repo, key)}
						/>
					{/if}
					{#if hands.length}
						<p class="{label} {decisions.length ? 'mt-5' : ''}">Hand-offs</p>
						<ul class="divide-y divide-[var(--border)]">
							{#each hands as h (h.id)}
								{@const st = stepStatus(h)}
								<li data-step={h.id} class="flex gap-2.5 py-3">
									<ArrowRightLeft
										size={14}
										class="mt-0.5 shrink-0 text-[var(--text-secondary)]"
										aria-hidden="true"
									/>
									<div class="min-w-0 flex-1 space-y-1">
										<p
											class="font-mono text-[13px] text-[var(--text-secondary)]"
										>
											{h.repo} → {h.to_repo || 'another repo'}
										</p>
										<p
											class="text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]"
										>
											{h.text}
										</p>
										<p class="text-xs text-[var(--text-secondary)]">
											{#if h.state === 'claimed'}{st.label} by {h.claim_by ||
													ownerWords(h) ||
													'the lead'}{h.claim_how
													? `: ${h.claim_how}`
													: ''}{:else if isSettled(h)}Confirmed{:else}<span
													class="text-[var(--warning)]">{st.label}</span
												>{/if}
										</p>
									</div>
									<time class="shrink-0 text-xs text-[var(--text-secondary)]"
										>{ago(h.at, now) || ''}</time
									>
								</li>
							{/each}
						</ul>
					{/if}
					{#if !decisions.length && !hands.length}{@render empty(
							'No decisions or hand-offs recorded'
						)}{/if}
				{:else}
					<ul class="divide-y divide-[var(--border)]">
						{#each peers as peer, i (i)}
							{@const st = peerState(work, peer)}
							<li data-agent class="py-2.5">
								<div class="flex items-center gap-2.5">
									{#if peer.session}
										<a
											data-session
											href="/s/{encodeURIComponent(peer.session_id)}"
											class="text-sm font-medium text-[var(--text-primary)] hover:underline"
											>{shortName(work, peer.name || 'unnamed agent')}</a
										>
									{:else}
										<span class="text-sm font-medium text-[var(--text-primary)]"
											>{shortName(work, peer.name || 'unnamed agent')}</span
										>
									{/if}
									<span class="ml-auto"><StateChip {...st} /></span>
								</div>
								{#if peer.doing}
									<p class="mt-0.5 text-sm text-[var(--text-secondary)]">
										{peer.doing}{#if peer.since}, for {age(
												peer.since,
												now
											)}{/if}
									</p>
								{/if}
								{#if peer.asked}
									<p
										class="mt-1 text-sm text-[var(--text-secondary)]"
										title={peer.asked}
									>
										Last asked {ago(peer.asked_at, now) ||
											exchangeTime(peer.asked_at)}:
										<span class="text-[var(--text-primary)]">{peer.asked}</span>
									</p>
									<p class="text-xs text-[var(--text-secondary)]">
										{peer.replied
											? `Replied ${ago(peer.replied_at, now)}`
											: 'No reply yet'}
									</p>
								{/if}
							</li>
						{/each}
						{#each others as w (w.id)}
							{@const line = workerLine(w)}
							<li data-worker={w.id} class="flex items-baseline gap-2.5 py-2.5">
								{#if w.session?.ref}
									<a
										href="/s/{encodeURIComponent(w.id)}"
										class="text-sm font-medium text-[var(--text-primary)] hover:underline"
										>{shortName(work, w.who || w.id.slice(0, 8))}</a
									>
								{:else}
									<span class="text-sm font-medium text-[var(--text-primary)]"
										>{shortName(work, w.who || w.id.slice(0, 8))}</span
									>
								{/if}
								{#if line}<span class="ml-auto text-xs text-[var(--text-secondary)]"
										>{line}</span
									>{/if}
							</li>
						{/each}
					</ul>
					{#if !peers.length && !others.length}{@render empty(
							joined ? 'Nobody has worked here yet' : 'Agents not read'
						)}{/if}
				{/if}
			</div>
		</div>
	</div>
{/if}
