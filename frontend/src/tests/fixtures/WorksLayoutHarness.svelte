<script lang="ts">
	import type { WorksResponse } from '$lib/api-types';
	import Layout from '../../routes/works/+layout.svelte';
	import EscTaker from './EscTaker.svelte';
	import WorksCtxProbe from './WorksCtxProbe.svelte';

	let {
		data,
		escTaker = false
	}: { data: { works: Promise<WorksResponse | null> }; escTaker?: boolean } = $props();
</script>

<Layout {data}>
	<WorksCtxProbe />
</Layout>
{#if escTaker}
	<EscTaker />
{/if}
