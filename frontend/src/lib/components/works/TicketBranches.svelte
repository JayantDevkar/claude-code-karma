<script lang="ts">
	import { FolderGit2, GitBranch, GitPullRequest, Link2, TriangleAlert } from 'lucide-svelte';
	import type { Work, WorkTicket } from '$lib/api-types';
	import {
		branchMark,
		isMissingBranch,
		isWorktreePath,
		shortWhere,
		ticketBranches
	} from '$lib/utils/works';
	import StateChip from './StateChip.svelte';

	interface Props {
		work: Work;
		ticket: WorkTicket;
		/** local-agent joined the record; without it branches and PRs were not read */
		joined: boolean;
	}

	let { ticket, joined }: Props = $props();

	const branches = $derived(ticketBranches(ticket, joined));
</script>

<div class="space-y-1.5">
	{#if ticket.status}
		<div><StateChip tone="idle" label={ticket.status} /></div>
	{/if}
	{#if branches.length}
		<ul class="space-y-1.5">
			{#each branches as branch, j (j)}
				{@const mark = branchMark(branch, ticket.repo)}
				<li class="min-w-0 text-xs">
					<div class="flex flex-wrap items-center gap-x-3 gap-y-1">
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
									<Link2 size={11} class="shrink-0" aria-hidden="true" />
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
							<FolderGit2 size={12} class="shrink-0" aria-hidden="true" />
							<span class="truncate font-mono">{shortWhere(branch.where)}</span>
						</div>
					{:else if branch.where && isMissingBranch(branch.where)}
						<div class="mt-0.5 flex min-w-0 items-center gap-1 text-[var(--warning)]">
							<TriangleAlert size={12} class="shrink-0" aria-hidden="true" />
							<span>{branch.where}</span>
						</div>
					{:else if branch.where}
						<div class="mt-0.5 text-[var(--text-muted)]">{branch.where}</div>
					{/if}
				</li>
			{/each}
		</ul>
	{:else}
		<p class="text-xs text-[var(--text-muted)]">
			{joined ? 'Not started' : 'Branches not read'}
		</p>
	{/if}
</div>
