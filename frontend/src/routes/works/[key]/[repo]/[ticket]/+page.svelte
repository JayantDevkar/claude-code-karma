<script lang="ts">
	import { page } from '$app/stores';
	import TicketPanel from '$lib/components/works/TicketPanel.svelte';
	import { getWorksCtx } from '$lib/utils/works-context';

	const ctx = getWorksCtx();

	const repo = $derived($page.params.repo ?? '');
	const ticket = $derived($page.params.ticket ?? '');
	const work = $derived(ctx.status === 'ready' ? ctx.find($page.params.key ?? '') : null);
</script>

<!-- The layout draws this inside its panel only once the Work is found -->
{#if work && repo && ticket}
	<TicketPanel {work} {repo} {ticket} joined={ctx.joined} now={ctx.now} />
{/if}
