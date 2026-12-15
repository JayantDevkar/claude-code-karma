<script lang="ts">
	import { Check, Copy, GitCommitHorizontal } from 'lucide-svelte';
	import type { Work, WorkCommit } from '$lib/api-types';
	import { copyToClipboard } from '$lib/utils';
	import { credit } from '$lib/utils/works-chain';
	import { ago } from '$lib/utils/works-view';
	import SessionMark from './SessionMark.svelte';
	import { shortName } from './WorkLineMap.svelte';

	interface Props {
		work: Work;
		/** Newest first */
		commits: WorkCommit[];
		/** All of the ticket's commits, copies included */
		total: number;
		now: number;
		/** The ticket's repo; a commit of another repo names its own */
		repo?: string;
		/** Show the newest this many, the rest behind a button */
		limit?: number;
	}

	let { work, commits, total, now, repo = '', limit = Infinity }: Props = $props();

	let all = $state(false);
	const visible = $derived(all ? commits : commits.slice(0, limit));

	// older output holds only the newest commits of each repo, so a count of the rest would be wrong
	const cut = $derived(work.read === 'kept' && total > commits.length);

	/** Laid out the way GitHub does: one box per day, newest day first */
	const days = $derived.by(() => {
		const groups: { day: string; commits: WorkCommit[] }[] = [];
		for (const c of visible) {
			const t = Date.parse(c.at);
			const day = Number.isNaN(t)
				? 'Date unknown'
				: new Date(t).toLocaleDateString('en-US', {
						month: 'short',
						day: 'numeric',
						year: 'numeric'
					});
			const last = groups.at(-1);
			if (last?.day === day) last.commits.push(c);
			else groups.push({ day, commits: [c] });
		}
		return groups;
	});

	const FOUND: Record<string, string> = {
		gone: 'no longer in git',
		rewritten: 'rewritten since'
	};

	let copied = $state('');
	async function copySha(c: WorkCommit) {
		if (await copyToClipboard(c.sha)) {
			copied = c.id;
			setTimeout(() => (copied = copied === c.id ? '' : copied), 2000);
		}
	}
</script>

{#if commits.length}
	<ol class="relative space-y-4 border-l border-[var(--border)] pl-5">
		{#each days as group (group.day)}
			<li class="relative">
				<span
					class="absolute top-0.5 -left-[1.6rem] flex h-4 w-4 items-center justify-center bg-[var(--bg-base)] text-[var(--text-secondary)]"
					aria-hidden="true"><GitCommitHorizontal size={14} /></span
				>
				<h3 class="text-[13px] text-[var(--text-secondary)]">Commits on {group.day}</h3>
				<ul
					class="mt-2 divide-y divide-[var(--border)] overflow-hidden rounded-lg border border-[var(--border)]"
				>
					{#each group.commits as c (c.id)}
						{@const who = credit(work, c)}
						{@const elsewhere = !!repo && c.repo !== repo}
						<li data-commit={c.id} class="flex items-start gap-3 px-3.5 py-2.5">
							<div class="min-w-0 flex-1">
								<p
									data-subject
									class="truncate text-sm font-medium text-[var(--text-primary)]"
									title={c.subject}
								>
									{c.subject}
								</p>
								<p
									class="mt-1 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-xs text-[var(--text-secondary)]"
								>
									<SessionMark mark={who.mark} letter={who.letter} />
									{#if who.name}
										{#if who.session?.ref}
											<a
												href="/s/{encodeURIComponent(c.session)}"
												class="font-medium text-[var(--text-primary)] hover:underline"
												>{shortName(work, who.name)}</a
											>
										{:else}
											<span class="font-medium text-[var(--text-primary)]"
												>{shortName(work, who.name)}</span
											>
										{/if}
										<span>committed {ago(c.at, now)}</span>
										{#if c.way === 'timing'}<span
												title="Credited by when it happened, not by the session's own output"
												>(by timing)</span
											>{/if}
									{:else}
										<span>{who.words}, {ago(c.at, now)}</span>
									{/if}
									{#if elsewhere}<span>in {c.repo}</span>{/if}
									{#if c.copied_from}<span
											>copied from {c.copied_from.slice(0, 7)}</span
										>{/if}
									{#if FOUND[c.found]}<span class="text-[var(--warning)]"
											>{FOUND[c.found]}</span
										>{/if}
								</p>
							</div>
							{#if c.branches.length}
								<span
									data-branches
									class="hidden max-w-[8rem] truncate pt-0.5 font-mono text-xs text-[var(--text-secondary)] sm:block"
									title={c.branches.join(', ')}>{c.branches[0]}</span
								>
							{/if}
							<button
								type="button"
								onclick={() => copySha(c)}
								title="Copy the full commit id"
								class="inline-flex h-7 shrink-0 items-center gap-1.5 rounded-md border border-[var(--border)] px-2 font-mono text-xs text-[var(--text-primary)] hover:border-[var(--text-secondary)]"
							>
								{c.sha.slice(0, 7)}
								{#if copied === c.id}<Check
										size={12}
										class="text-[var(--success)]"
										aria-hidden="true"
									/>{:else}<Copy
										size={12}
										class="text-[var(--text-secondary)]"
										aria-hidden="true"
									/>{/if}
							</button>
						</li>
					{/each}
				</ul>
			</li>
		{/each}
	</ol>
	{#if visible.length < commits.length}
		<button
			type="button"
			onclick={() => (all = true)}
			class="mt-3 ml-5 min-h-10 rounded-lg border border-[var(--border)] px-3 text-[13px] text-[var(--text-primary)] hover:border-[var(--text-secondary)]"
			>Show all {commits.length} commits</button
		>
	{/if}
	{#if cut}
		<p data-showing class="mt-2 text-xs text-[var(--text-secondary)]">
			Showing {commits.length} of {total}
		</p>
	{/if}
{/if}
