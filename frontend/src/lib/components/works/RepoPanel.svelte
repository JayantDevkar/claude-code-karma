<script lang="ts">
	import {
		ChevronRight,
		FolderGit2,
		GitBranch,
		GitPullRequest,
		Link2,
		TriangleAlert
	} from 'lucide-svelte';
	import type { Work, WorkPeer } from '$lib/api-types';
	import {
		branchMark,
		exchangeTime,
		isMissingBranch,
		isWorktreePath,
		shortWhere,
		ticketBranches
	} from '$lib/utils/works';
	import {
		age,
		ago,
		handoffs,
		hasActionSteps,
		isSettled,
		needItems,
		repoHref,
		workRepos,
		type ViewTone
	} from '$lib/utils/works-view';
	import DecisionList from './DecisionList.svelte';
	import NeedsYou from './NeedsYou.svelte';
	import StateChip from './StateChip.svelte';
	import StepList from './StepList.svelte';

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
	const nextUnknown = $derived(!work.closed && hasActionSteps(work) && !work.next_known);
	const hasSteps = $derived(work.steps.some((s) => s.repo === repo && s.kind !== 'check'));
	const next = $derived(
		work.steps
			.filter((s) => s.repo === repo && s.kind !== 'check' && !isSettled(s))
			.sort((a, b) => Number(b.ready) - Number(a.ready))
	);
	const tickets = $derived(work.tickets.filter((t) => t.repo === repo));
	const hands = $derived(handoffs(work).filter((s) => s.repo === repo || s.to_repo === repo));
	const decisions = $derived(work.decisions.filter((d) => d.repo === repo));
	const peers = $derived(work.peers.filter((p) => p.repo === repo));

	function chip(peer: WorkPeer): { tone: ViewTone; label: string } {
		const label = peer.state === 'busy' ? 'working' : peer.state || 'state unknown';
		if (peer.needs && !work.closed) return { tone: 'needs', label };
		if (peer.state === 'busy') return { tone: 'working', label };
		return { tone: peer.state === 'blocked' ? 'open' : 'idle', label };
	}

	const routineLine = (peer: WorkPeer) =>
		peer.routine.map((r) => `${r.name} ${r.count}`).join(' · ');

	const waitingLine = (on: string, since: string) =>
		`waiting${on ? ` on ${on}` : ''} · ${age(since, now) || 'age unknown'}`;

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

		<NeedsYou
			items={needs}
			scopeLabel={repo}
			{now}
			nextKnown={nextUnknown ? false : undefined}
			expanded
		/>

		<section aria-labelledby="repo-steps-heading" class="space-y-1">
			<h2 id="repo-steps-heading" class="text-base font-semibold text-[var(--text-primary)]">
				Next steps
			</h2>
			{#if next.length}
				<StepList steps={next} {now} closed={!!work.closed} />
			{:else}
				{@render empty(hasSteps ? 'No steps waiting' : 'No steps recorded yet')}
			{/if}
		</section>

		<section aria-labelledby="repo-tickets-heading" class="space-y-1">
			<h2
				id="repo-tickets-heading"
				class="text-base font-semibold text-[var(--text-primary)]"
			>
				Tickets
			</h2>
			{#if tickets.length}
				<ul class="divide-y divide-[var(--border)]">
					{#each tickets as ticket, i (i)}
						{@const branches = ticketBranches(ticket, joined)}
						<li class="space-y-1 py-1.5">
							<div
								class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1"
							>
								<a
									data-ticket
									data-sveltekit-noscroll
									href={repoHref(work, repo, ticket.key)}
									class="inline-flex min-h-11 min-w-0 flex-1 basis-48 items-center gap-2 rounded-md hover:underline"
								>
									<span
										class="font-mono text-xs font-medium text-[var(--text-secondary)]"
										>{ticket.key}</span
									>
									<span
										class="min-w-0 text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]"
										>{ticket.title}</span
									>
									<ChevronRight
										size={14}
										class="shrink-0 text-[var(--text-muted)]"
										aria-hidden="true"
									/>
								</a>
								{#if ticket.status}
									<StateChip tone="idle" label={ticket.status} />
								{/if}
							</div>
							{#if branches.length}
								<ul class="space-y-1.5">
									{#each branches as branch, j (j)}
										{@const mark = branchMark(branch, ticket.repo)}
										<li class="min-w-0 text-xs">
											<div
												class="flex flex-wrap items-center gap-x-3 gap-y-1"
											>
												<span
													class="inline-flex min-w-0 items-center gap-1 font-mono text-[var(--text-primary)] [overflow-wrap:anywhere]"
												>
													<GitBranch
														size={12}
														class="shrink-0 text-[var(--text-muted)]"
														aria-hidden="true"
													/>
													{branch.name}
												</span>
												{#if mark}
													<span
														class="inline-flex items-center gap-1 rounded-full border border-[var(--border)] px-1.5 text-[11px] leading-[18px] text-[var(--text-secondary)]"
														title={branch.linked
															? `Linked to ${ticket.key} by hand; the branch is in ${branch.repo || ticket.repo}`
															: `The branch is in ${branch.repo}`}
													>
														{#if branch.linked}
															<Link2
																size={11}
																class="shrink-0"
																aria-hidden="true"
															/>
														{/if}
														{mark}
													</span>
												{/if}
												{#if branch.pr}
													<span
														class="inline-flex items-center gap-1 text-[var(--text-secondary)]"
													>
														<GitPullRequest
															size={12}
															class="shrink-0 text-[var(--text-muted)]"
															aria-hidden="true"
														/>
														{branch.pr}
													</span>
												{/if}
											</div>
											{#if branch.where && isWorktreePath(branch.where)}
												<div
													class="mt-0.5 flex min-w-0 items-center gap-1 text-[var(--text-muted)]"
													title={branch.where}
												>
													<FolderGit2
														size={12}
														class="shrink-0"
														aria-hidden="true"
													/>
													<span class="truncate font-mono"
														>{shortWhere(branch.where)}</span
													>
												</div>
											{:else if branch.where && isMissingBranch(branch.where)}
												<div
													class="mt-0.5 flex min-w-0 items-center gap-1 text-[var(--warning)]"
												>
													<TriangleAlert
														size={12}
														class="shrink-0"
														aria-hidden="true"
													/>
													<span>{branch.where}</span>
												</div>
											{:else if branch.where}
												<div class="mt-0.5 text-[var(--text-muted)]">
													{branch.where}
												</div>
											{/if}
										</li>
									{/each}
								</ul>
							{:else}
								<p class="text-xs text-[var(--text-muted)]">
									{joined ? 'Not started' : 'Branches not read'}
								</p>
							{/if}
						</li>
					{/each}
				</ul>
			{:else}
				{@render empty('No tickets in this repo')}
			{/if}
		</section>

		<section aria-labelledby="repo-handoffs-heading" class="space-y-1">
			<h2
				id="repo-handoffs-heading"
				class="text-base font-semibold text-[var(--text-primary)]"
			>
				Hand-offs that touch this repo
			</h2>
			{#if hands.length}
				<StepList steps={hands} {now} closed={!!work.closed} />
			{:else}
				{@render empty('None recorded yet')}
			{/if}
		</section>

		<section aria-labelledby="repo-decisions-heading" class="space-y-1">
			<h2
				id="repo-decisions-heading"
				class="text-base font-semibold text-[var(--text-primary)]"
			>
				Decisions
			</h2>
			{#if decisions.length}
				<DecisionList {decisions} all={work.decisions} {now} limit={5} />
			{:else}
				{@render empty('None recorded yet')}
			{/if}
		</section>

		<section aria-labelledby="repo-agent-heading" class="space-y-2">
			<h2 id="repo-agent-heading" class="text-base font-semibold text-[var(--text-primary)]">
				The agent
			</h2>
			{#each peers as peer, i (i)}
				<div class="space-y-1.5">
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
						<StateChip {...chip(peer)} />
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
			{:else}
				{@render empty(joined ? 'No agent: the lead works here' : 'Agents not read')}
			{/each}
		</section>
	</div>
{/if}
