<script lang="ts">
	import SkeletonBox from './SkeletonBox.svelte';
	import SkeletonText from './SkeletonText.svelte';
	import SkeletonStatsGrid from './SkeletonStatsGrid.svelte';
</script>

<!-- Same order as the session and subagent pages: name, facts, tabs, numbers, prompt, tools -->
<div>
	<!-- Breadcrumb -->
	<div class="mb-4">
		<SkeletonText width="250px" size="xs" />
	</div>

	<!-- Name and facts -->
	<div class="mb-6 border-b border-[var(--border)] pb-6">
		<SkeletonText width="220px" size="xl" class="mb-3" />
		<SkeletonText width="300px" size="xs" />
	</div>

	<!-- Tabs -->
	<div
		class="mx-auto mb-6 flex w-fit max-w-full items-center gap-1 overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] p-1"
	>
		{#each Array(5) as _, i (i)}
			<SkeletonBox width="100px" height="36px" rounded="md" />
		{/each}
	</div>

	<div class="space-y-6">
		<SkeletonStatsGrid count={4} />

		{#each [2, 5] as lines (lines)}
			<div class="rounded-lg border border-[var(--border)] bg-[var(--bg-base)] p-4">
				<SkeletonText width="120px" size="sm" class="mb-4" />
				<SkeletonText {lines} size="sm" />
			</div>
		{/each}
	</div>
</div>
