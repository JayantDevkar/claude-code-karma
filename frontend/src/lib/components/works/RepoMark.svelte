<script lang="ts">
	import { Clock } from 'lucide-svelte';
	import type { ViewTone } from '$lib/utils/works-view';

	interface Props {
		tone: ViewTone;
		repo: string;
	}

	let { tone, repo }: Props = $props();

	const MARKS: Record<ViewTone, { shape: string; words: string }> = {
		needs: { shape: 'bg-[var(--accent)] text-[var(--bg-base)]', words: 'needs you' },
		working: { shape: 'bg-[var(--success)]', words: 'working' },
		waiting: {
			shape: 'border-2 border-[var(--info)] bg-[var(--bg-base)] text-[var(--info)]',
			words: 'waiting'
		},
		idle: { shape: 'border-2 border-[var(--text-muted)] bg-[var(--bg-base)]', words: 'idle' },
		open: { shape: 'border-2 border-[var(--text-muted)] bg-[var(--bg-base)]', words: 'idle' }
	};
</script>

<span
	data-repo-dot
	data-state={tone}
	aria-hidden="true"
	class="relative flex h-6 w-6 shrink-0 items-center justify-center rounded-full {MARKS[tone]
		.shape}"
>
	{#if tone === 'needs'}
		<span class="text-xs leading-none font-bold">!</span>
	{:else if tone === 'waiting'}
		<Clock size={12} strokeWidth={2.5} />
	{/if}
</span>
<span class="sr-only">{repo}: {MARKS[tone].words}</span>
