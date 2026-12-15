<script lang="ts">
	import { FolderGit2, GitBranch, GitPullRequest, Link2, TriangleAlert } from 'lucide-svelte';
	import type { Work, WorkKeptBranch, WorkTicket } from '$lib/api-types';
	import {
		branchMark,
		isMissingBranch,
		isWorktreePath,
		shortWhere,
		ticketBranches
	} from '$lib/utils/works';
	import { stageDate } from '$lib/utils/works-chain';
	import StageRail from './StageRail.svelte';

	interface Props {
		work: Work;
		ticket: WorkTicket;
		/** local-agent joined the record; without it branches and PRs were not read */
		joined: boolean;
		/** Draw a rail for each counting branch with stages, when two or more count; the ticket's own panel does */
		rails?: boolean;
	}

	let { ticket, joined, rails = false }: Props = $props();

	const KEPT_MARKS: Record<string, string> = { history: 'history', origin: 'on origin only' };

	const branches = $derived(ticketBranches(ticket, joined));
	const kept = $derived(ticket.kept_branches);
	// a history branch, or one with a mark the page does not know, does not count toward the ticket's stage
	const counts = (branch: WorkKeptBranch) => branch.mark === 'gone' || branch.mark === 'origin';
	const counted = $derived(
		[...branches, ...kept.filter(counts)].filter((b) => b.stages.length > 0).length
	);
	// one counting branch is the ticket's own rail again
	const branchRails = $derived(rails && counted >= 2);

	/** Empty for a mark the page does not know, so no pill is drawn */
	function keptMark(branch: WorkKeptBranch): string {
		if (branch.mark === 'gone') {
			return ['branch gone', stageDate(branch.gone_at)].filter(Boolean).join(' ');
		}
		return KEPT_MARKS[branch.mark] ?? '';
	}
</script>

{#snippet name(text: string)}
	<span
		class="inline-flex min-w-0 items-center gap-1 font-mono text-[var(--text-primary)] [overflow-wrap:anywhere]"
	>
		<GitBranch size={12} class="shrink-0 text-[var(--text-secondary)]" aria-hidden="true" />
		{text}
	</span>
{/snippet}

{#snippet pr(text: string)}
	<span class="inline-flex items-center gap-1 text-[var(--text-secondary)]">
		<GitPullRequest
			size={12}
			class="shrink-0 text-[var(--text-secondary)]"
			aria-hidden="true"
		/>
		{text}
	</span>
{/snippet}

<div class="space-y-1.5">
	{#if branches.length || kept.length}
		<ul class="space-y-1.5">
			{#each branches as branch, j (j)}
				{@const mark = branchMark(branch, ticket.repo)}
				<li data-branch={branch.name} class="min-w-0 text-xs">
					<div class="flex flex-wrap items-center gap-x-3 gap-y-1">
						{@render name(branch.name)}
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
							{@render pr(branch.pr)}
						{/if}
					</div>
					{#if branch.where && isWorktreePath(branch.where)}
						<div
							class="mt-0.5 flex min-w-0 items-center gap-1 text-[var(--text-secondary)]"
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
						<div class="mt-0.5 text-[var(--text-secondary)]">{branch.where}</div>
					{/if}
					{#if branchRails && branch.stages.length}
						<div class="mt-1.5">
							<StageRail stages={branch.stages} size="full" label={branch.name} />
						</div>
					{/if}
				</li>
			{/each}
			{#each kept as branch, j (j)}
				{@const mark = keptMark(branch)}
				<li data-kept-branch={branch.name} class="min-w-0 text-xs">
					<div class="flex flex-wrap items-center gap-x-3 gap-y-1">
						{@render name(branch.name)}
						{#if mark}
							<span
								data-kept-mark={branch.mark}
								class="inline-flex items-center rounded-full border border-[var(--border-hover)] px-1.5 text-[11px] leading-[18px] text-[var(--text-secondary)]"
								>{mark}</span
							>
						{/if}
						{#if branch.pr}
							{@render pr(branch.pr)}
						{/if}
					</div>
					{#if branchRails && counts(branch) && branch.stages.length}
						<div class="mt-1.5">
							<StageRail stages={branch.stages} size="full" label={branch.name} />
						</div>
					{/if}
				</li>
			{/each}
		</ul>
	{:else}
		<p class="text-xs text-[var(--text-secondary)]">
			{joined ? 'No branch yet' : 'Branches not read'}
		</p>
	{/if}
</div>
