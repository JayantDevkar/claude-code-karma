<script lang="ts">
	import { formatTokens } from '$lib/utils';

	interface Props {
		title: string;
		value: string | number;
		description?: string;
		footnote?: string;
		class?: string;
		// Token breakdown visualization
		tokenIn?: number;
		tokenOut?: number;
	}

	let {
		title,
		value,
		description,
		footnote,
		class: className = '',
		tokenIn,
		tokenOut
	}: Props = $props();

	let totalTokens = $derived((tokenIn ?? 0) + (tokenOut ?? 0));
	let hasTokenBreakdown = $derived(
		tokenIn !== undefined && tokenOut !== undefined && totalTokens > 0
	);
	let inPercent = $derived(totalTokens > 0 ? ((tokenIn ?? 0) / totalTokens) * 100 : 0);
</script>

<!-- One cell of StatsGrid; the grid supplies the box around it -->
<div
	class="@container min-w-0 border-r border-b border-[var(--border)] px-3 py-3 lg:px-4 {className}"
>
	<dt class="text-[11px] uppercase tracking-wide text-[var(--text-muted)]">{title}</dt>
	<dd
		class="mt-1 truncate text-lg font-semibold tabular-nums text-[var(--text-primary)] @min-[130px]:text-xl"
		title={String(value)}
	>
		{value}
	</dd>

	{#if description}
		<dd class="mt-0.5 text-xs text-[var(--text-muted)]">{description}</dd>
	{/if}

	{#if hasTokenBreakdown}
		<dd class="mt-1.5">
			<div
				class="flex h-1 overflow-hidden rounded-full bg-[var(--nav-teal)]"
				aria-hidden="true"
			>
				<div class="bg-[var(--accent)]" style="width: {inPercent}%"></div>
			</div>
			<div class="mt-1 flex flex-wrap gap-x-3 text-xs tabular-nums text-[var(--text-muted)]">
				<span class="flex items-center gap-1">
					<span class="h-1.5 w-1.5 rounded-full bg-[var(--accent)]"></span>
					In {formatTokens(tokenIn)}
				</span>
				<span class="flex items-center gap-1">
					<span class="h-1.5 w-1.5 rounded-full bg-[var(--nav-teal)]"></span>
					Out {formatTokens(tokenOut)}
				</span>
			</div>
		</dd>
	{/if}

	{#if footnote}
		<dd class="mt-0.5 text-xs text-[var(--text-muted)]">{footnote}</dd>
	{/if}
</div>
