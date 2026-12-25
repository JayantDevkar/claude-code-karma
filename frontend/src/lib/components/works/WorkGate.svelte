<script lang="ts">
	import type { Snippet } from 'svelte';
	import EmptyState from '$lib/components/ui/EmptyState.svelte';

	interface Props {
		/** down: the API did not answer; missing: no Work has this key, closed ones included */
		status: 'loading' | 'down' | 'missing' | 'ok';
		workKey: string;
		children: Snippet;
	}

	let { status, workKey, children }: Props = $props();
</script>

{#if status === 'loading'}
	<div class="space-y-4" role="status" aria-busy="true" aria-label="Loading the Work">
		<div class="h-16 animate-pulse rounded-lg bg-[var(--bg-subtle)]"></div>
		<div class="grid gap-3 min-[900px]:grid-cols-2">
			{#each [0, 1] as i (i)}
				<div
					class="h-24 animate-pulse rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)]"
				></div>
			{/each}
		</div>
		<div
			class="h-64 animate-pulse rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)]"
		></div>
	</div>
{:else if status === 'down'}
	<EmptyState
		title="Could not load Works"
		description="Karma's API did not answer. Check that it is running, then refresh."
	/>
{:else if status === 'missing'}
	<EmptyState
		title="No Work with the key {workKey}"
		description="local-agent has no record of it, open or closed."
	>
		<a
			href="/works"
			class="inline-flex min-h-11 items-center rounded-md border border-[var(--border)] px-3 text-sm text-[var(--text-primary)] hover:bg-[var(--bg-muted)]"
		>
			Back to all work
		</a>
	</EmptyState>
{:else}
	{@render children()}
{/if}
