<script lang="ts">
	import type { WorksResponse } from '$lib/api-types';
	import Layout from '../../routes/works/+layout.svelte';
	import WorksCtxProbe from './WorksCtxProbe.svelte';

	let { data }: { data: { works: Promise<WorksResponse | null> } } = $props();
</script>

<Layout {data}>
	<WorksCtxProbe />
</Layout>
