<script lang="ts">
	import { ExternalLink, GitPullRequest } from 'lucide-svelte';
	import type { Work } from '$lib/api-types';
	import { linearUrl, ticketBranches } from '$lib/utils/works';
	import { nextStep, ticketColumn } from '$lib/utils/works-chain';
	import { latestFirst, needItems, nextUnknown, repoHref } from '$lib/utils/works-view';
	import CommitList from './CommitList.svelte';
	import DecisionList from './DecisionList.svelte';
	import NeedsYou from './NeedsYou.svelte';
	import StageRail from './StageRail.svelte';
	import StateChip from './StateChip.svelte';
	import TaskDigest from './TaskDigest.svelte';
	import TicketBranches from './TicketBranches.svelte';

	interface Props {
		work: Work;
		repo: string;
		/** The ticket's key */
		ticket: string;
		/** local-agent joined the record; without it branches and PRs were not read */
		joined: boolean;
		now: number;
	}

	let { work, repo, ticket: key, joined, now }: Props = $props();

	const ticket = $derived(work.tickets.find((t) => t.repo === repo && t.key === key));
	const needs = $derived(needItems(work, { repo, ticket: key }));
	const tasks = $derived(
		latestFirst(work.tasks.filter((t) => t.repo === repo && t.ticket === key))
	);
	const decisions = $derived(work.decisions.filter((d) => d.repo === repo && d.ticket === key));
	const peers = $derived(work.peers.filter((p) => p.repo === repo));
	const tracker = $derived(linearUrl(work, key));
	const prs = $derived(ticket ? ticketBranches(ticket, joined).filter((b) => b.pr) : []);
	const column = $derived(ticket ? ticketColumn(work, ticket) : null);
	const next = $derived(nextStep(work, repo, key));
</script>

{#if !ticket}
	<h2
		tabindex="-1"
		class="text-lg font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]"
	>
		{repo} has no ticket {key} in {work.key}
	</h2>
{:else}
	<div class="space-y-6">
		<header class="space-y-1.5">
			<div class="font-mono text-xs font-medium text-[var(--text-secondary)]">
				{#if ticket.karma_ticket}
					<a
						data-karma-ticket
						href="/tickets/{ticket.karma_ticket.provider}/{encodeURIComponent(
							ticket.karma_ticket.external_key
						)}"
						class="inline-flex min-h-11 items-center underline underline-offset-2"
						>{ticket.key}</a
					>
				{:else if tracker}
					<a
						data-tracker
						href={tracker}
						target="_blank"
						rel="noopener noreferrer"
						class="inline-flex min-h-11 items-center gap-1 underline underline-offset-2"
					>
						{ticket.key}
						<ExternalLink size={12} class="shrink-0" aria-hidden="true" />
						<span class="sr-only">(opens in a new tab)</span>
					</a>
				{:else}
					<span>{ticket.key}</span>
				{/if}
			</div>
			<h2
				tabindex="-1"
				class="text-lg font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]"
			>
				{ticket.title}
			</h2>
			{#if ticket.status}
				<div><StateChip tone="idle" label={ticket.status} /></div>
			{/if}
			<StageRail
				stages={column === null || column === 'unread' ? null : ticket.stages}
				size="full"
				label={ticket.key}
			/>
			{#if next}
				<p data-next class="text-sm [overflow-wrap:anywhere]">
					<span class="text-xs text-[var(--text-muted)]">Next</span>
					<span class="text-[var(--text-primary)]">{next.text}</span>
				</p>
			{/if}
			<TicketBranches {work} {ticket} {joined} rails />
		</header>

		<div data-sveltekit-noscroll class="hidden has-[*]:block">
			<NeedsYou
				items={needs}
				scopeLabel="this ticket"
				{now}
				nextKnown={nextUnknown(work) ? false : undefined}
				expanded
				here={repoHref(work, repo, key)}
			/>
		</div>

		{#if ticket.commits.length}
			<section aria-labelledby="ticket-commits-heading" class="space-y-2">
				<h2
					id="ticket-commits-heading"
					class="text-base font-semibold text-[var(--text-primary)]"
				>
					Commits, latest first
				</h2>
				<CommitList
					{work}
					commits={ticket.commits}
					total={ticket.commit_count}
					{now}
					repo={ticket.repo}
				/>
			</section>
		{/if}

		<section aria-labelledby="ticket-tasks-heading" class="space-y-2">
			<h2
				id="ticket-tasks-heading"
				class="text-base font-semibold text-[var(--text-primary)]"
			>
				Tasks, latest first
			</h2>
			{#if tasks.length}
				<ul class="space-y-3">
					{#each tasks as task (task.id)}
						<li><TaskDigest {task} workKey={work.key} {now} /></li>
					{/each}
				</ul>
			{:else}
				<p class="text-sm text-[var(--text-muted)]">No task recorded for this ticket yet</p>
			{/if}
		</section>

		{#if decisions.length}
			<section aria-labelledby="ticket-decisions-heading" class="space-y-1">
				<h2
					id="ticket-decisions-heading"
					class="text-base font-semibold text-[var(--text-primary)]"
				>
					Decisions
				</h2>
				<DecisionList {decisions} all={work.decisions} {now} limit={5} />
			</section>
		{/if}

		{#if peers.length || prs.length}
			<section aria-labelledby="ticket-deeper-heading" class="space-y-1">
				<h2
					id="ticket-deeper-heading"
					class="text-base font-semibold text-[var(--text-primary)]"
				>
					Go deeper
				</h2>
				<ul class="space-y-1">
					{#each peers as peer, i (i)}
						<li>
							{#if peer.session}
								<a
									data-session
									href="/s/{encodeURIComponent(peer.session_id)}"
									class="inline-flex min-h-11 items-center text-sm font-medium text-[var(--text-primary)] underline underline-offset-2 [overflow-wrap:anywhere]"
									>{peer.name || 'unnamed agent'}</a
								>
								<p class="text-xs text-[var(--text-muted)]">
									Every tool call and message behind this ticket
								</p>
							{:else}
								<span
									class="text-sm font-medium text-[var(--text-primary)] [overflow-wrap:anywhere]"
									>{peer.name || 'unnamed agent'}</span
								>
								<p class="text-xs text-[var(--text-muted)]">
									This session is not in karma yet
								</p>
							{/if}
						</li>
					{/each}
					{#each prs as branch, i (i)}
						<li
							class="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-sm text-[var(--text-primary)]"
						>
							<GitPullRequest
								size={14}
								class="shrink-0 text-[var(--text-muted)]"
								aria-hidden="true"
							/>
							{branch.pr}
							<span
								class="font-mono text-xs text-[var(--text-muted)] [overflow-wrap:anywhere]"
								>{branch.name}</span
							>
						</li>
					{/each}
				</ul>
			</section>
		{/if}
	</div>
{/if}
