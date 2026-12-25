<script lang="ts">
	import { STAT_COLUMNS, STAT_LAST_CELL } from '$lib/components/StatsGrid.svelte';
	import SkeletonText from './SkeletonText.svelte';

	interface Props {
		count?: 2 | 3 | 4 | 5;
	}

	let { count = 4 }: Props = $props();
</script>

<div class="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--bg-base)]">
	<div class="-mr-px -mb-px grid {STAT_COLUMNS[count]}">
		{#each Array(count) as _, i (i)}
			<div
				class="min-w-0 border-r border-b border-[var(--border)] px-3 py-3 lg:px-4 {i ===
				count - 1
					? (STAT_LAST_CELL[count] ?? '')
					: ''}"
			>
				<SkeletonText width="80px" size="xs" class="mb-2" />
				<SkeletonText width="60px" size="xl" />
			</div>
		{/each}
	</div>
</div>
