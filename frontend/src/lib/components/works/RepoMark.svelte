<script lang="ts">
	import { Clock } from 'lucide-svelte';
	import type { ViewTone } from '$lib/utils/works-view';

	interface Props {
		tone: ViewTone;
		repo: string;
		/** The state in words, from repoState */
		label: string;
	}

	let { tone, repo, label }: Props = $props();

	const SHAPES: Record<ViewTone, string> = {
		needs: 'bg-[var(--accent)] text-[var(--bg-base)]',
		working: 'bg-[var(--success)]',
		waiting: 'border-2 border-[var(--info)] bg-[var(--bg-base)] text-[var(--info)]',
		idle: 'border-2 border-[var(--text-muted)] bg-[var(--bg-base)]',
		open: 'border-2 border-[var(--text-muted)] bg-[var(--bg-base)]'
	};
</script>

<span
	data-repo-dot
	data-state={tone}
	aria-hidden="true"
	class="relative flex h-6 w-6 shrink-0 items-center justify-center rounded-full {SHAPES[tone]}"
>
	{#if tone === 'needs'}
		<span class="text-xs leading-none font-bold">!</span>
	{:else if tone === 'waiting'}
		<Clock size={12} strokeWidth={2.5} />
	{/if}
</span>
<span class="sr-only">{repo}: {label.toLowerCase()}</span>
