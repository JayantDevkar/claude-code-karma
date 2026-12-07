<script lang="ts">
	import { page } from '$app/stores';
	import RepoPanel from '$lib/components/works/RepoPanel.svelte';
	import { getWorksCtx } from '$lib/utils/works-context';

	const ctx = getWorksCtx();

	const repo = $derived($page.params.repo ?? '');
	const work = $derived(ctx.status === 'ready' ? ctx.find($page.params.key ?? '') : null);
</script>

<!-- The layout draws this inside its panel only once the Work is found -->
{#if work && repo}
	<RepoPanel {work} {repo} joined={ctx.joined} now={ctx.now} />
{/if}
