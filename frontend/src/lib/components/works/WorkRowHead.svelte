<script lang="ts">
	import { TriangleAlert } from 'lucide-svelte';
	import type { Work } from '$lib/api-types';
	import { changedSince, leadName, workChip, workCounts, workHref } from '$lib/utils/works-view';
	import StateChip from './StateChip.svelte';

	interface Props {
		work: Work;
		joined: boolean;
		/** Not read here; the head has no age line, but takes the props every row-level piece takes */
		now: number;
		/** When the user last looked at this Work; empty if never */
		seen: string;
	}

	let { work, joined, seen }: Props = $props();

	const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;

	const counts = $derived(workCounts(work, joined));
	const chip = $derived(workChip(work));

	const lead = $derived(leadName(work));
	const leadState = $derived(!work.closed && work.lead_state ? work.lead_state : '');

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
</script>

<div class="min-w-0 space-y-1.5">
	<div class="flex min-w-0 items-start gap-1.5">
		<a
			href={workHref(work)}
			data-work={work.key}
			class="block min-w-0 py-1 text-sm leading-snug font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere] hover:underline"
		>
			<span class="font-mono text-xs font-medium text-[var(--text-secondary)]"
				>{work.key}</span
			>
			{#if work.title}
				{work.title}
			{/if}
		</a>
		{#if counts.needs}
			<span
				data-needs-count
				aria-hidden="true"
				class="mt-1 inline-flex h-5 min-w-5 shrink-0 items-center justify-center rounded-full bg-[var(--accent)] px-1.5 text-xs font-bold text-[var(--bg-base)]"
				>{counts.needs}</span
			>
		{/if}
	</div>
	<div class="space-y-1 text-xs text-[var(--text-secondary)]">
		<StateChip tone={chip.tone} label={chip.label} />
		{#if lead}
			<p class="[overflow-wrap:anywhere]">
				<span class="sr-only">Lead </span>{lead}{leadState ? ` · ${leadState}` : ''}
			</p>
		{/if}
		{#if after}
			<p title={after} class="line-clamp-2 [overflow-wrap:anywhere]">{after}</p>
		{/if}
		{#if work.problems.length}
			<p class="flex items-center gap-1 text-[var(--warning)]">
				<TriangleAlert size={12} class="shrink-0" aria-hidden="true" />
				Record partly unreadable ({work.problems.length})
			</p>
		{/if}
		{#if checksLine}
			<p>{checksLine}</p>
		{/if}
		{#if sinceLine}
			<p class="font-medium text-[var(--text-primary)]">{sinceLine}</p>
		{/if}
	</div>
</div>
