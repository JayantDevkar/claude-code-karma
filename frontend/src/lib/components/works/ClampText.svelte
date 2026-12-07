<script lang="ts">
	import type { HTMLAttributes } from 'svelte/elements';

	interface Props extends HTMLAttributes<HTMLParagraphElement> {
		text: string;
		/** How many lines show while folded */
		lines?: number;
	}

	let { text, lines = 4, class: extra = '', ...rest }: Props = $props();

	let open = $state(false);

	const long = $derived(text.split('\n').length > lines || text.length > lines * 80);
</script>

<p
	{...rest}
	data-clamp-text
	style="--lines: {lines}"
	class="whitespace-pre-line [overflow-wrap:anywhere] {extra}"
	class:clamp={long && !open}
>
	{text}
</p>
{#if long}
	<button
		type="button"
		aria-expanded={open}
		onclick={() => (open = !open)}
		class="inline-flex min-h-11 items-center text-xs font-medium text-[var(--text-secondary)] underline-offset-2 hover:text-[var(--text-primary)] hover:underline"
	>
		{open ? 'Show less' : 'Show all'}
	</button>
{/if}

<style>
	.clamp {
		display: -webkit-box;
		-webkit-box-orient: vertical;
		-webkit-line-clamp: var(--lines);
		line-clamp: var(--lines);
		overflow: hidden;
	}
</style>
