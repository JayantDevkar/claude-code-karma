<script lang="ts" module>
	export interface SummaryCell {
		label: string;
		value: string;
		sub?: string;
		/** The tab this cell opens, when the strip has onNavigate */
		tab?: string;
		title?: string;
	}
</script>

<script lang="ts">
	interface Props {
		cells: SummaryCell[];
		onNavigate?: (tab: string) => void;
	}

	let { cells, onNavigate }: Props = $props();

	const cols: Record<number, string> = {
		3: 'grid-cols-3',
		4: 'grid-cols-2 sm:grid-cols-4',
		5: 'grid-cols-2 sm:grid-cols-3 lg:grid-cols-5'
	};
</script>

{#snippet body(cell: SummaryCell)}
	<div class="text-[11px] uppercase tracking-wide text-[var(--text-muted)]">{cell.label}</div>
	<div class="mt-1 text-xl font-semibold tabular-nums text-[var(--text-primary)]">
		{cell.value}
	</div>
	{#if cell.sub}
		<div class="mt-0.5 truncate text-xs text-[var(--text-muted)]">{cell.sub}</div>
	{/if}
{/snippet}

<!-- The cells share borders: each draws its right and bottom edge, and the grid hides the outer ones -->
<div class="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--bg-base)]">
	<div class="-mr-px -mb-px grid {cols[cells.length] ?? 'grid-cols-2 sm:grid-cols-3'}">
		{#each cells as cell (cell.label)}
			{#if cell.tab && onNavigate}
				<button
					type="button"
					onclick={() => onNavigate?.(cell.tab!)}
					title={cell.title ?? `Open ${cell.label.toLowerCase()}`}
					class="flex min-w-0 flex-col items-stretch justify-start border-r border-b border-[var(--border)] px-4 py-3 text-left transition-colors hover:bg-[var(--bg-subtle)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[var(--accent)]"
				>
					{@render body(cell)}
				</button>
			{:else}
				<div
					class="min-w-0 border-r border-b border-[var(--border)] px-4 py-3"
					title={cell.title}
				>
					{@render body(cell)}
				</div>
			{/if}
		{/each}
	</div>
</div>
