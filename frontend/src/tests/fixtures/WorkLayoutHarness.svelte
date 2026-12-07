<script lang="ts">
	import type { WorksResponse } from '$lib/api-types';
	import { setWorksCtx } from '$lib/utils/works-context';
	import Layout from '../../routes/works/[key]/+layout.svelte';

	interface Props {
		res: WorksResponse | null;
		status: 'loading' | 'down' | 'ready';
		now: number;
		hasClosed?: boolean;
		/** Resolves true when the closed Works arrived */
		loadClosed?: () => Promise<boolean>;
	}

	let props: Props = $props();
	let arrived = $state(false);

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
		get hasClosed() {
			return arrived || (props.hasClosed ?? false);
		},
		get now() {
			return props.now;
		},
		get refreshing() {
			return false;
		},
		refresh: async () => {},
		loadClosed: async () => {
			if (await props.loadClosed?.()) arrived = true;
		},
		find: (key) => props.res?.works.find((w) => w.key === key) ?? null
	});
</script>

<Layout>
	<h2>infra in ENG-100</h2>
</Layout>
