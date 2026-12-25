<script lang="ts">
	import { modelColorConfig } from '$lib/utils';
	import { getModelColor, getModelDisplayName } from '$lib/utils/model-names';

	interface Props {
		/** Model ids, most used first */
		models: string[];
		/** How many to name before folding the rest into "+N" */
		max?: number;
		/** Shown after the name, e.g. how many agents ran on it */
		count?: number;
		size?: 'sm' | 'md';
	}

	let { models, max = 1, count, size = 'sm' }: Props = $props();

	// Two dated ids of one model read as one name
	const named = $derived([
		...new Map(models.map((id) => [getModelDisplayName(id), id])).entries()
	]);
	const shown = $derived(named.slice(0, max));
	const hidden = $derived(named.slice(max));
	const title = $derived(
		named.length > 1
			? `Models, most used first: ${named.map(([name]) => name).join(', ')}`
			: `Model: ${models[0] ?? ''}`
	);
</script>

{#if named.length > 0}
	<span class="inline-flex items-center gap-1 whitespace-nowrap" {title}>
		{#each shown as [name, id] (name)}
			<span
				class="inline-flex items-center rounded border font-medium tabular-nums {size ===
				'md'
					? 'px-2 py-0.5 text-xs'
					: 'px-1.5 py-px text-[11px]'} {modelColorConfig[getModelColor([id])].badge}"
				style="color: {modelColorConfig[getModelColor([id])].text}"
			>
				{name}{#if count && count > 1}<span class="ml-1">×{count}</span>{/if}
			</span>
		{/each}
		{#if hidden.length > 0}
			<span class="text-[11px] text-[var(--text-muted)]">+{hidden.length}</span>
		{/if}
	</span>
{/if}
