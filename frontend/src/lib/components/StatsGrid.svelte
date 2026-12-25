<script lang="ts" module>
	export const STAT_COLUMNS: Record<number, string> = {
		1: 'grid-cols-1',
		2: 'grid-cols-2',
		3: 'grid-cols-2 sm:grid-cols-3',
		4: 'grid-cols-2 sm:grid-cols-4',
		5: 'grid-cols-2 md:grid-cols-5'
	};

	/** With an odd count, the last cell fills the two-column row on narrow screens. */
	export const STAT_LAST_CELL: Record<number, string> = {
		3: 'max-sm:col-span-2',
		5: 'max-md:col-span-2'
	};
</script>

<script lang="ts">
	import type { StatItem } from '$lib/api-types';
	import StatsCard from './StatsCard.svelte';

	interface Props {
		stats: StatItem[];
		class?: string;
	}

	let { stats, class: className = '' }: Props = $props();
</script>

{#if stats.length > 0}
	<!-- Same strip as conversation/SummaryStrip: cells draw right and bottom edges, the box hides the outer ones -->
	<div
		class="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--bg-base)] {className}"
	>
		<dl class="-mr-px -mb-px grid {STAT_COLUMNS[stats.length] ?? 'grid-cols-2 sm:grid-cols-3'}">
			{#each stats as stat, i (stat.title)}
				<StatsCard
					title={stat.title}
					value={stat.value}
					description={stat.description}
					footnote={stat.footnote}
					tokenIn={stat.tokenIn}
					tokenOut={stat.tokenOut}
					class={i === stats.length - 1 ? (STAT_LAST_CELL[stats.length] ?? '') : ''}
				/>
			{/each}
		</dl>
	</div>
{/if}
