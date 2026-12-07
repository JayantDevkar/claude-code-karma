<script lang="ts">
	import type { WorksResponse } from '$lib/api-types';
	import { setWorksCtx } from '$lib/utils/works-context';
	import Page from '../../routes/works/+page.svelte';

	interface Props {
		res: WorksResponse | null;
		status: 'loading' | 'down' | 'ready';
		now: number;
		/** Closed Works are already in res */
		hasClosed?: boolean;
		/** Resolves true when the closed Works arrived */
		loadClosed?: () => Promise<boolean>;
		refresh?: () => Promise<void>;
		refreshing?: boolean;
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
			return props.refreshing ?? false;
		},
		refresh: async () => props.refresh?.(),
		loadClosed: async () => {
			if (await props.loadClosed?.()) arrived = true;
		},
		find: (key) => props.res?.works.find((w) => w.key === key) ?? null
	});
</script>

<Page />
