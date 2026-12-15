<script lang="ts">
	import { TriangleAlert } from 'lucide-svelte';
	import type { Work } from '$lib/api-types';
	import { workWaits } from '$lib/utils/works-plan';
	import {
		changedSince,
		leadName,
		needItems,
		workChip,
		workCounts,
		workHref
	} from '$lib/utils/works-view';
	import NeedsCloud from './NeedsCloud.svelte';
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
	// "Needs you" is said once, by the amber button below; the chip says what the lead is doing
	const chip = $derived.by(() => {
		const c = workChip(work);
		if (!work.closed && !work.lead) return { tone: 'open' as const, label: 'No lead yet' };
		if (c.tone !== 'needs') return c;
		if (work.lead_busy) return { tone: 'working' as const, label: 'Lead busy' };
		return work.lead_state === 'not running'
			? { tone: 'idle' as const, label: 'Lead stopped' }
			: { tone: 'idle' as const, label: 'Idle' };
	});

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

	// What waits on you lives in the row, and opens in place
	const waits = $derived(workWaits(work, needItems(work)));
	let cloudOpen = $state(false);
	let needsBtn = $state<HTMLElement | null>(null);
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
	</div>
	{#if waits.length}
		<button
			type="button"
			bind:this={needsBtn}
			data-needs-count
			aria-haspopup="dialog"
			aria-expanded={cloudOpen}
			onclick={() => (cloudOpen = !cloudOpen)}
			class="inline-flex min-h-8 items-center gap-1.5 rounded-full border border-[var(--warning)]/50 bg-[var(--warning-subtle)] py-0.5 pr-3 pl-1 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--warning)]"
		>
			<span
				class="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-[var(--warning)] px-1 font-bold text-[var(--bg-base)]"
				aria-hidden="true">{waits.length}</span
			>{waits.length === 1 ? 'Needs you' : 'Need you'}
		</button>
	{/if}
	<div class="space-y-1 text-xs text-[var(--text-secondary)]">
		<StateChip tone={chip.tone} label={chip.label} />
		{#if lead}
			<p class="[overflow-wrap:anywhere]">
				<span class="sr-only">Lead </span>{lead}{leadState ? `, ${leadState}` : ''}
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

{#if cloudOpen && needsBtn}
	<NeedsCloud {work} items={waits} anchor={needsBtn} onclose={() => (cloudOpen = false)} />
{/if}
