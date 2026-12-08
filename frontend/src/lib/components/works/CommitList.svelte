<script lang="ts">
	import type { Work, WorkCommit } from '$lib/api-types';
	import { stageDate } from '$lib/utils/works-chain';
	import CreditLine from './CreditLine.svelte';

	interface Props {
		work: Work;
		/** Newest first */
		commits: WorkCommit[];
		/** All of the ticket's commits, copies included */
		total: number;
		now: number;
		/** The ticket's repo; a commit of another repo names its own */
		repo?: string;
	}

	let { work, commits, total, now, repo = '' }: Props = $props();

	// older output holds only the newest commits of each repo, so a count of the rest would be wrong
	const cut = $derived(work.read === 'kept' && total > commits.length);

	/** Words for a commit that is no longer where it was made; empty for one that is */
	function foundWords(c: WorkCommit): string {
		if (c.found === 'gone') return 'gone with its branch';
		if (c.found === 'rewritten') return 'rewritten';
		return c.found === 'other' ? c.raw_found : '';
	}
</script>

{#if commits.length}
	<ul class="space-y-2.5">
		{#each commits as c (c.id)}
			{@const found = foundWords(c)}
			{@const date = stageDate(c.at)}
			<li data-commit={c.id} class="min-w-0 space-y-0.5">
				<p data-subject class="text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]">
					{c.subject}
				</p>
				<div
					class="flex flex-wrap items-start gap-x-2.5 gap-y-0.5 text-xs text-[var(--text-muted)]"
				>
					<CreditLine {work} commit={c} {now} showRepo={!!repo && c.repo !== repo} />
					{#if date}<span>{date}</span>{/if}
					{#if c.branches.length}
						<span data-branches class="font-mono [overflow-wrap:anywhere]"
							>{c.branches.join(', ')}</span
						>
					{/if}
					{#if c.copied_from}
						<span>copied from {c.copied_from.slice(0, 7)}</span>
					{/if}
					{#if found}
						<span
							class="rounded-full border border-[var(--border-hover)] px-1.5 text-[11px] leading-[18px] text-[var(--text-secondary)] [overflow-wrap:anywhere]"
							>{found}</span
						>
					{/if}
				</div>
			</li>
		{/each}
	</ul>
	{#if cut}
		<p data-showing class="mt-2 text-xs text-[var(--text-muted)]">
			Showing {commits.length} of {total}
		</p>
	{/if}
{/if}
