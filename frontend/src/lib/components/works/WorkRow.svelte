<script lang="ts">
	import { Clock } from 'lucide-svelte';
	import type { Work } from '$lib/api-types';
	import {
		ago,
		changedSince,
		repoTone,
		workCounts,
		workHref,
		workRepos,
		type ViewTone
	} from '$lib/utils/works-view';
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

	const MARKS: Record<ViewTone, { shape: string; words: string }> = {
		needs: { shape: 'bg-[var(--accent)] text-[var(--bg-base)]', words: 'needs you' },
		working: { shape: 'bg-[var(--success)]', words: 'working' },
		waiting: {
			shape: 'border-2 border-[var(--info)] bg-[var(--bg-base)] text-[var(--info)]',
			words: 'waiting'
		},
		idle: { shape: 'border-2 border-[var(--text-muted)] bg-[var(--bg-base)]', words: 'idle' },
		open: { shape: 'border-2 border-[var(--text-muted)] bg-[var(--bg-base)]', words: 'idle' }
	};

	const counts = $derived(workCounts(work, joined));
	const repos = $derived(
		workRepos(work).map((repo) => {
			const tone = repoTone(work, repo);
			return { repo, tone, label: `${repo}: ${MARKS[tone].words}` };
		})
	);

	const chip = $derived.by((): { tone: ViewTone; label: string } => {
		if (work.closed) return { tone: 'idle', label: 'Closed' };
		if (counts.needs)
			return {
				tone: 'needs',
				label: counts.needs === 1 ? '1 needs you' : `${counts.needs} need you`
			};
		if (repos.some((r) => r.tone === 'working')) return { tone: 'working', label: 'Working' };
		if (work.steps.length && !work.next_known)
			return { tone: 'open', label: 'Next steps unknown' };
		return { tone: 'idle', label: 'Idle' };
	});

	const prLine = $derived.by(() => {
		if (!joined) return 'PRs not read';
		const line = `${plural(counts.prsOpen, 'PR')} open, ${counts.prsMerged} merged`;
		return counts.ticketsNotStarted
			? `${line} · ${plural(counts.ticketsNotStarted, 'ticket')} not started`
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
			<ul class="flex min-w-0 flex-wrap gap-y-3">
				{#each repos as r, i (r.repo)}
					<li class="relative flex w-20 flex-col items-center gap-1 text-center">
						{#if i > 0}
							<span
								aria-hidden="true"
								class="absolute top-[11px] left-0 h-0.5 w-1/2 bg-[var(--border)]"
							></span>
						{/if}
						{#if i < repos.length - 1}
							<span
								aria-hidden="true"
								class="absolute top-[11px] right-0 h-0.5 w-1/2 bg-[var(--border)]"
							></span>
						{/if}
						<span
							data-repo-dot
							data-state={r.tone}
							aria-hidden="true"
							class="relative flex h-6 w-6 items-center justify-center rounded-full {MARKS[
								r.tone
							].shape}"
						>
							{#if r.tone === 'needs'}
								<span class="text-xs leading-none font-bold">!</span>
							{:else if r.tone === 'waiting'}
								<Clock size={12} strokeWidth={2.5} />
							{/if}
						</span>
						<span class="sr-only">{r.label}</span>
						<span
							aria-hidden="true"
							class="text-[11px] leading-tight text-[var(--text-secondary)] [overflow-wrap:anywhere]"
							>{r.repo}</span
						>
					</li>
				{/each}
			</ul>
		{/if}

		<div class="min-w-0 space-y-1 text-xs text-[var(--text-secondary)]">
			<StateChip tone={chip.tone} label={chip.label} />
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
