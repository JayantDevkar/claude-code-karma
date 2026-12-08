<script lang="ts">
	import type { WorksResponse } from '$lib/api-types';
	import { setWorksCtx } from '$lib/utils/works-context';
	import Page from '../../routes/works/[key]/[repo]/[ticket]/+page.svelte';

	interface Props {
		res: WorksResponse | null;
		status: 'loading' | 'down' | 'ready';
		now: number;
	}

	let props: Props = $props();

	setWorksCtx({
		get res() {
			return props.res;
		},
		get status() {
			return props.status;
		},
		get joined() {
			return props.res?.source === 'local-agent';
		},
		hasClosed: false,
		get now() {
			return props.now;
		},
		refreshing: false,
		stale: false,
		refresh: async () => {},
		loadClosed: async () => {},
		find: (key) => props.res?.works.find((w) => w.key === key) ?? null
	});
</script>

<Page />
