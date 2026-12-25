<script lang="ts">
	import { FolderGit2 } from 'lucide-svelte';

	interface Props {
		branches: string[];
		directories: string[];
	}

	let { branches, directories }: Props = $props();

	// A long session visits a dozen worktrees; the first few answer "where", the rest wait
	const PREVIEW = 3;
	let expanded = $state(false);

	const lists = $derived(
		[
			{ label: 'Folders', items: directories },
			{ label: 'Branches', items: branches }
		].filter((list) => list.items.length > 0)
	);
	const hidden = $derived(lists.reduce((n, l) => n + Math.max(0, l.items.length - PREVIEW), 0));
</script>

{#if lists.length > 0}
	<div class="rounded-lg border border-[var(--border)] bg-[var(--bg-base)] p-4">
		<div class="mb-3 flex items-center gap-2">
			<FolderGit2 size={15} strokeWidth={2} class="shrink-0 text-[var(--text-muted)]" />
			<h3 class="text-sm font-medium text-[var(--text-primary)]">Where it ran</h3>
		</div>
		<div class="grid gap-x-8 gap-y-3 {lists.length > 1 ? 'md:grid-cols-[2fr_1fr]' : ''}">
			{#each lists as list (list.label)}
				<div class="min-w-0">
					<h4 class="text-xs text-[var(--text-muted)]">
						{list.label}{list.items.length > 1 ? ` (${list.items.length})` : ''}
					</h4>
					<ul class="mt-1.5 space-y-1">
						{#each expanded ? list.items : list.items.slice(0, PREVIEW) as item (item)}
							<li
								class="font-mono text-xs [overflow-wrap:anywhere] text-[var(--text-secondary)]"
							>
								{item}
							</li>
						{/each}
					</ul>
				</div>
			{/each}
		</div>
		{#if hidden > 0}
			<button
				type="button"
				class="mt-3 text-xs font-medium text-[var(--accent)] hover:underline"
				aria-expanded={expanded}
				onclick={() => (expanded = !expanded)}
			>
				{expanded ? 'Show fewer' : `Show ${hidden} more`}
			</button>
		{/if}
	</div>
{/if}
