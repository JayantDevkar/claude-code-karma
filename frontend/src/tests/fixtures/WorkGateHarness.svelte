<script lang="ts">
	import WorkGate from '$lib/components/works/WorkGate.svelte';

	let { status, workKey }: { status: string; workKey: string } = $props();
</script>

<WorkGate status={status as 'loading' | 'down' | 'missing' | 'ok'} {workKey}>
	<span>inside</span>
</WorkGate>
