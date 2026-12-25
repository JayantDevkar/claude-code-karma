<script lang="ts">
	import SkeletonBox from './SkeletonBox.svelte';
	import SkeletonText from './SkeletonText.svelte';
	import SkeletonStatsGrid from './SkeletonStatsGrid.svelte';
	import SkeletonSessionCard from './SkeletonSessionCard.svelte';
</script>

<div>
	<!-- Breadcrumb -->
	<div class="mb-2">
		<SkeletonText width="200px" size="xs" />
	</div>

	<!-- Header -->
	<div class="mb-6">
		<SkeletonText width="250px" size="xl" class="mb-2" />
		<SkeletonText width="min(350px, 100%)" size="sm" />
	</div>

	<!-- Tabs -->
	<div
		class="mx-auto mb-6 flex w-fit max-w-full items-center gap-1 overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] p-1"
	>
		{#each Array(5) as _, i (i)}
			<SkeletonBox width="100px" height="36px" rounded="md" />
		{/each}
	</div>

	<div class="mb-6">
		<SkeletonStatsGrid count={5} />
	</div>

	<!-- Session Cards Grid -->
	<div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
		{#each Array(6) as _}
			<SkeletonSessionCard />
		{/each}
	</div>
</div>
