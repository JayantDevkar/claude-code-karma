<script lang="ts">
	import { ChevronRight } from 'lucide-svelte';
	import type { Work, WorkPeer } from '$lib/api-types';
	import { exchangeTime } from '$lib/utils/works';
	import { repoWorkers, STAGE_LABEL, stageDate, ticketColumn } from '$lib/utils/works-chain';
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
		peerState,
		repoHref,
		workRepos
	} from '$lib/utils/works-view';
	import DecisionList from './DecisionList.svelte';
	import NeedsYou from './NeedsYou.svelte';
	import StageRail from './StageRail.svelte';
	import StateChip from './StateChip.svelte';
	import StepList from './StepList.svelte';
	import TaskDigest from './TaskDigest.svelte';
	import TicketBranches from './TicketBranches.svelte';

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
	const hasSteps = $derived(work.steps.some((s) => s.repo === repo && s.kind !== 'check'));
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
	const decisions = $derived(work.decisions.filter((d) => d.repo === repo));
	const peers = $derived(work.peers.filter((p) => p.repo === repo));
	// the live agents are drawn from `peers`; the rest of who worked here follow them
	const others = $derived(repoWorkers(work, repo).filter((w) => !w.agent));
	const dropped = $derived(work.dropped.filter((d) => d.repo === repo));
	const missing = $derived(
		[
			hasSteps ? '' : 'next steps',
			hands.length ? '' : 'hand-offs',
			decisions.length ? '' : 'decisions'
		].filter(Boolean)
	);

	const routineLine = (peer: WorkPeer) =>
		peer.routine.map((r) => `${r.name} ${r.count}`).join(' · ');

	const waitingLine = (on: string, since: string) =>
		`waiting${on ? ` on ${on}` : ''} · ${age(since, now) || 'age unknown'}`;

	const plural = (n: number) => `${n} commit${n === 1 ? '' : 's'}`;

	/** What the record says of a session's work here; older output gives no counts and no last time */
	function workerLine(w: RepoWorker): string {
		const kept = work.read === 'kept';
		const last = kept ? stageDate(w.lastAt) : '';
		return [
			kept && w.commits > 0 ? plural(w.commits) : '',
			kept && w.timing > 0 ? `${w.timing} by timing` : '',
			!kept && w.timing > 0 ? 'by timing' : '',
			last ? `last ${last}` : '',
			w.replacedAt ? ['replaced', stageDate(w.replacedAt)].filter(Boolean).join(' ') : '',
			kept && !w.session ? "not in this Work's list" : ''
		]
			.filter(Boolean)
			.join(' · ');
	}

	const reachedWord = (reached: string) =>
		(STAGE_LABEL as Record<string, string>)[reached] ?? reached;

	/** "2 h ago · Dec 6, 1:05 PM" */
	const when = (iso: string) =>
		[ago(iso, now) || 'age unknown', exchangeTime(iso)].filter(Boolean).join(' · ');
</script>

{#snippet empty(text: string)}
	<p class="text-sm text-[var(--text-muted)]">{text}</p>
{/snippet}

{#if !known}
	<h2
		tabindex="-1"
		class="text-lg font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]"
	>
		{work.key} has no repo called {repo}
	</h2>
{:else}
	<div class="space-y-6">
		<header class="space-y-1">
			<h2
				tabindex="-1"
				class="text-lg font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]"
			>
				<span class="font-mono">{repo}</span>
				<span class="text-sm font-normal text-[var(--text-secondary)]">in {work.key}</span>
			</h2>
			{#if part}
				<p
					class="text-sm whitespace-pre-line text-[var(--text-primary)] [overflow-wrap:anywhere]"
				>
					{part}
				</p>
			{:else}
				{@render empty('No part recorded yet')}
			{/if}
		</header>

		<div data-sveltekit-noscroll class="hidden has-[*]:block">
			<NeedsYou
				items={needs}
				scopeLabel={repo}
				{now}
				nextKnown={nextUnknown(work) ? false : undefined}
				expanded
				here={repoHref(work, repo)}
			/>
		</div>

		{#if latest}
			<section aria-labelledby="repo-latest-heading" class="space-y-2">
				<h2
					id="repo-latest-heading"
					class="text-base font-semibold text-[var(--text-primary)]"
				>
					Latest task
				</h2>
				<TaskDigest task={latest} workKey={work.key} {now} />
			</section>
		{/if}

		{#if hasSteps}
			<section aria-labelledby="repo-steps-heading" class="space-y-1">
				<h2
					id="repo-steps-heading"
					class="text-base font-semibold text-[var(--text-primary)]"
				>
					Next steps
				</h2>
				{#if next.length}
					<StepList steps={next} {now} closed={!!work.closed} />
				{:else}
					{@render empty('No steps waiting')}
				{/if}
			</section>
		{/if}

		<section aria-labelledby="repo-tickets-heading" class="space-y-1">
			<h2
				id="repo-tickets-heading"
				class="text-base font-semibold text-[var(--text-primary)]"
			>
				Tickets
			</h2>
			{#if tickets.length}
				<ul class="divide-y divide-[var(--border)]">
					{#each tickets as ticket (ticket.key)}
						{@const column = ticketColumn(work, ticket)}
						<li class="space-y-1 py-1.5">
							<div data-ticket-row class="flex items-start gap-2">
								<a
									data-ticket
									data-sveltekit-noscroll
									href={repoHref(work, repo, ticket.key)}
									class="flex min-h-11 min-w-0 flex-1 items-baseline gap-2 rounded-md py-3 hover:underline"
								>
									<span
										data-ticket-key
										class="shrink-0 font-mono text-xs font-medium whitespace-nowrap text-[var(--text-secondary)]"
										>{ticket.key}</span
									>
									<span
										class="min-w-0 flex-1 text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]"
										>{ticket.title}</span
									>
									<ChevronRight
										size={14}
										class="shrink-0 self-center text-[var(--text-muted)]"
										aria-hidden="true"
									/>
								</a>
								{#if ticket.status}
									<span class="mt-3 shrink-0"
										><StateChip tone="idle" label={ticket.status} /></span
									>
								{/if}
							</div>
							<StageRail
								stages={column === null || column === 'unread'
									? null
									: ticket.stages}
								size="full"
								label={ticket.key}
							/>
							<TicketBranches {work} {ticket} {joined} />
						</li>
					{/each}
				</ul>
			{:else}
				{@render empty('No tickets in this repo')}
			{/if}
		</section>

		{#if loose.length}
			<section aria-labelledby="repo-loose-heading" class="space-y-2">
				<h2
					id="repo-loose-heading"
					class="text-base font-semibold text-[var(--text-primary)]"
				>
					Tasks with no ticket
				</h2>
				<ul class="space-y-3">
					{#each loose as task (task.id)}
						<li><TaskDigest {task} workKey={work.key} {now} /></li>
					{/each}
				</ul>
			</section>
		{/if}

		{#if hands.length}
			<section aria-labelledby="repo-handoffs-heading" class="space-y-1">
				<h2
					id="repo-handoffs-heading"
					class="text-base font-semibold text-[var(--text-primary)]"
				>
					Hand-offs that touch this repo
				</h2>
				<StepList steps={hands} {now} closed={!!work.closed} />
			</section>
		{/if}

		{#if decisions.length}
			<section aria-labelledby="repo-decisions-heading" class="space-y-1">
				<h2
					id="repo-decisions-heading"
					class="text-base font-semibold text-[var(--text-primary)]"
				>
					Decisions
				</h2>
				<DecisionList {decisions} all={work.decisions} {now} limit={5} />
			</section>
		{/if}

		<section aria-labelledby="repo-agent-heading" class="space-y-2">
			<h2 id="repo-agent-heading" class="text-base font-semibold text-[var(--text-primary)]">
				Who worked here
			</h2>
			{#each peers as peer, i (i)}
				<div data-agent class="space-y-1.5">
					<div class="flex flex-wrap items-center gap-x-3 gap-y-1">
						{#if peer.session}
							<a
								data-session
								href="/s/{encodeURIComponent(peer.session_id)}"
								class="inline-flex min-h-11 items-center text-sm font-medium text-[var(--text-primary)] [overflow-wrap:anywhere] hover:underline"
								>{peer.name || 'unnamed agent'}</a
							>
						{:else}
							<span
								class="text-sm font-medium text-[var(--text-primary)] [overflow-wrap:anywhere]"
								title="This session is not in karma yet"
								>{peer.name || 'unnamed agent'}</span
							>
						{/if}
						<StateChip {...peerState(work, peer)} />
						{#if peer.doing || peer.since}
							<span
								class="text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]"
							>
								{#if peer.doing}<span data-agent-doing>{peer.doing}</span>{/if}
								{#if peer.since}<span data-agent-since
										>· {age(peer.since, now) || 'age unknown'}</span
									>{/if}
							</span>
						{/if}
					</div>
					{#if peer.routine.length}
						<p class="text-xs text-[var(--text-muted)] [overflow-wrap:anywhere]">
							Routine {routineLine(peer)}
						</p>
					{/if}
					{#each peer.routine.filter((r) => r.state === 'waiting') as step, j (j)}
						<p class="text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]">
							{waitingLine(step.on, step.since)}
						</p>
					{/each}
					{#if !hasSteps && peer.asked}
						<div class="space-y-1 text-xs">
							<p class="text-[var(--text-muted)] [overflow-wrap:anywhere]">
								Asked{peer.asked_by ? ` by ${peer.asked_by}` : ''} · {when(
									peer.asked_at
								)}
							</p>
							<p
								title={peer.asked}
								class="line-clamp-3 text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]"
							>
								{peer.asked}
							</p>
							{#if peer.replied}
								<p class="text-[var(--text-muted)]">
									Replied · {when(peer.replied_at)}
								</p>
								<p
									title={peer.replied}
									class="line-clamp-3 text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]"
								>
									{peer.replied}
								</p>
							{:else}
								<p class="text-[var(--text-muted)]">No reply yet</p>
							{/if}
						</div>
					{/if}
				</div>
			{/each}
			{#if others.length}
				<ul class="space-y-1">
					{#each others as w (w.id)}
						{@const name = w.who || w.id.slice(0, 8)}
						{@const line = workerLine(w)}
						<li
							data-worker={w.id}
							class="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 text-sm"
						>
							{#if w.session?.ref}
								<a
									href="/s/{encodeURIComponent(w.id)}"
									class="inline-flex min-h-11 items-center font-medium text-[var(--text-primary)] [overflow-wrap:anywhere] hover:underline"
									>{name}</a
								>
							{:else}
								<span
									class="font-medium text-[var(--text-primary)] [overflow-wrap:anywhere]"
									>{name}</span
								>
							{/if}
							{#if line}
								<span class="text-xs text-[var(--text-secondary)]">{line}</span>
							{/if}
						</li>
					{/each}
				</ul>
			{:else if !peers.length}
				{@render empty(joined ? 'No agent' : 'Agents not read')}
			{/if}
		</section>

		{#if dropped.length}
			<section aria-labelledby="repo-dropped-heading" class="space-y-1">
				<h2
					id="repo-dropped-heading"
					class="text-base font-semibold text-[var(--text-primary)]"
				>
					No longer in this Work
				</h2>
				<ul class="divide-y divide-[var(--border)]">
					{#each dropped as d, i (i)}
						<li
							data-dropped={d.key}
							class="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 py-1.5"
						>
							<span
								class="font-mono text-xs font-medium whitespace-nowrap text-[var(--text-secondary)]"
								>{d.key}</span
							>
							<span
								class="min-w-0 text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]"
								>{d.title}</span
							>
							{#if d.reached}
								<span class="text-xs text-[var(--text-muted)]"
									>reached {reachedWord(d.reached)}</span
								>
							{/if}
						</li>
					{/each}
				</ul>
			</section>
		{/if}

		{#if missing.length}
			<p class="text-xs text-[var(--text-muted)]">Not recorded yet: {missing.join(', ')}</p>
		{/if}
	</div>
{/if}
