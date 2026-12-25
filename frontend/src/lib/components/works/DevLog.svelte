<script lang="ts">
	import type { DevLogEntry } from '$lib/api-types';
	import { ago } from '$lib/utils/works-view';

	interface Props {
		entries: (DevLogEntry & { work: string })[];
		now: number;
	}

	let { entries, now }: Props = $props();

	const timeOf = (iso: string) => {
		const t = Date.parse(iso);
		return Number.isNaN(t) ? -Infinity : t;
	};

	/** Newest first; an entry with no readable time goes last */
	const newest = $derived(
		[...entries].sort((a, b) => {
			const [x, y] = [timeOf(a.at), timeOf(b.at)];
			return x === y ? 0 : x > y ? -1 : 1;
		})
	);
</script>

{#if entries.length}
	<section
		aria-label="Done for you in dev"
		class="rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] p-3 sm:p-4"
	>
		<h2 class="text-base font-semibold text-[var(--text-primary)]">Done for you in dev</h2>
		<p class="mt-0.5 text-xs text-[var(--text-secondary)]">
			Dev actions taken under a standing permission, newest first
		</p>
		<ul class="mt-3 divide-y divide-[var(--border)]">
			{#each newest as entry, i (i)}
				<li class="flex flex-wrap items-baseline gap-x-3 gap-y-1 py-2">
					<span
						class="min-w-0 flex-1 basis-56 text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]"
						>{entry.text}</span
					>
					<span
						class="flex flex-wrap gap-x-3 text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]"
						>{#each [entry.work, entry.repo, entry.tool, ago(entry.at, now) || 'age unknown'].filter(Boolean) as part, j (j)}<span
								>{part}</span
							>{/each}</span
					>
				</li>
			{/each}
		</ul>
	</section>
{/if}
