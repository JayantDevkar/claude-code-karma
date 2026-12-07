<script lang="ts">
	import { TriangleAlert } from 'lucide-svelte';
	import type { Work } from '$lib/api-types';
	import {
		ago,
		changedSince,
		nextUnknown,
		repoState,
		workCounts,
		workHref,
		workRepos,
		type ViewTone
	} from '$lib/utils/works-view';
	import RepoMark from './RepoMark.svelte';
	import StateChip from './StateChip.svelte';

	interface Props {
		work: Work;
		joined: boolean;
		now: number;
		/** When the user last looked at this Work; empty if never */
		seen: string;
	}

	let { work, joined, now, seen }: Props = $props();

	const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;

	const counts = $derived(workCounts(work, joined));
	const repos = $derived(workRepos(work).map((repo) => ({ repo, ...repoState(work, repo) })));
	const MAX_REPOS = 5;
	const shown = $derived(repos.length > MAX_REPOS ? repos.slice(0, MAX_REPOS - 1) : repos);
	const hidden = $derived(repos.slice(shown.length));
	const hiddenNames = $derived(hidden.map((r) => r.repo).join(', '));

	const chip = $derived.by((): { tone: ViewTone; label: string } => {
		if (work.closed) return { tone: 'idle', label: 'Closed' };
		if (counts.needs)
			return {
				tone: 'needs',
				label: counts.needs === 1 ? '1 needs you' : `${counts.needs} need you`
			};
		if (repos.some((r) => r.tone === 'working')) return { tone: 'working', label: 'Working' };
		if (nextUnknown(work)) return { tone: 'open', label: 'Next steps unknown' };
		return { tone: 'idle', label: 'Idle' };
	});

	const prLine = $derived.by(() => {
		if (!joined) return 'PRs not read';
		const line = `${plural(counts.prsOpen, 'PR')} open, ${counts.prsMerged} merged`;
		return counts.ticketsNoBranch
			? `${line} · ${plural(counts.ticketsNoBranch, 'ticket')} with no branch yet`
			: line;
	});

	const checksLine = $derived(
		counts.checks ? `${counts.checksProven} of ${plural(counts.checks, 'check')} proven` : ''
	);

	const sinceLine = $derived.by(() => {
		if (!seen) return '';
		const c = changedSince(work, seen);
		const parts = (
			[
				[c.tasks, 'task'],
				[c.decisions, 'decision'],
				[c.steps, 'step']
			] as const
		)
			.filter(([n]) => n > 0)
			.map(([n, word]) => plural(n, word));
		return parts.length ? `Since you last looked: ${parts.join(', ')}` : '';
	});

	const after = $derived(work.brief?.after.trim() ?? '');
	const briefAge = $derived(work.brief ? ago(work.brief.at, now) : '');
</script>

<a
	href={workHref(work)}
	data-work={work.key}
	class="block rounded-lg border border-[var(--border)] bg-[var(--bg-base)] p-4 hover:border-[var(--text-faint)] hover:bg-[var(--bg-subtle)] {work.closed
		? 'opacity-70'
		: ''}"
>
	<div
		class="grid gap-4 min-[900px]:grid-cols-[minmax(0,1.3fr)_minmax(0,1.2fr)_minmax(0,1fr)] min-[900px]:items-start"
	>
		<div class="min-w-0">
			<p class="font-mono text-xs font-medium text-[var(--text-secondary)]">{work.key}</p>
			<p
				class="mt-0.5 text-base font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]"
			>
				{work.title || work.key}
			</p>
			{#if after}
				<p class="mt-1 text-sm text-[var(--text-secondary)] [overflow-wrap:anywhere]">
					{after}
				</p>
				<p class="mt-1 text-xs text-[var(--text-muted)]">
					Brief recorded {briefAge || 'at an unknown time'}
				</p>
			{:else}
				<p class="mt-1 text-sm text-[var(--text-muted)]">No brief recorded yet</p>
			{/if}
		</div>

		{#if repos.length}
			<ul data-repo-strip class="flex min-w-0 flex-nowrap">
				{#each shown as r, i (r.repo)}
					<li
						class="relative flex max-w-20 min-w-0 flex-1 basis-0 flex-col items-center gap-1 text-center"
					>
						{#if i > 0}
							<span
								data-repo-line
								aria-hidden="true"
								class="absolute top-[11px] left-0 h-0.5 w-1/2 bg-[var(--border)]"
							></span>
						{/if}
						{#if i < shown.length - 1}
							<span
								data-repo-line
								aria-hidden="true"
								class="absolute top-[11px] right-0 h-0.5 w-1/2 bg-[var(--border)]"
							></span>
						{/if}
						<RepoMark tone={r.tone} repo={r.repo} label={r.label} />
						<span
							aria-hidden="true"
							title={r.repo}
							class="line-clamp-2 max-w-full text-[11px] leading-tight text-[var(--text-secondary)] [overflow-wrap:anywhere]"
							>{r.repo}</span
						>
					</li>
				{/each}
				{#if hidden.length}
					<li
						data-repo-more
						class="flex max-w-20 min-w-0 flex-1 basis-0 flex-col items-center gap-1"
					>
						<span
							aria-hidden="true"
							title={hiddenNames}
							class="flex h-6 items-center text-xs font-medium text-[var(--text-secondary)]"
							>+{hidden.length}</span
						>
						<span class="sr-only">{hidden.length} more repos: {hiddenNames}</span>
					</li>
				{/if}
			</ul>
		{/if}

		<div class="min-w-0 space-y-1 text-xs text-[var(--text-secondary)]">
			<StateChip tone={chip.tone} label={chip.label} />
			{#if work.problems.length}
				<p class="flex items-center gap-1 text-[var(--warning)]">
					<TriangleAlert size={12} class="shrink-0" aria-hidden="true" />
					Record partly unreadable ({work.problems.length})
				</p>
			{/if}
			<p>{prLine}</p>
			{#if checksLine}
				<p>{checksLine}</p>
			{/if}
			{#if sinceLine}
				<p class="font-medium text-[var(--text-primary)]">{sinceLine}</p>
			{/if}
		</div>
	</div>
</a>
