<script lang="ts">
	import { getWorksCtx } from '$lib/utils/works-context';

	const ctx = getWorksCtx();
</script>

<p data-testid="status">{ctx.status}</p>
<p data-testid="count">{ctx.res?.works.length ?? -1}</p>
<p data-testid="closed">{ctx.hasClosed}</p>
<p data-testid="joined">{ctx.joined}</p>
<p data-testid="found">{ctx.find('ENG-100')?.key ?? 'none'}</p>
<p data-testid="refreshing">{ctx.refreshing}</p>
<p data-testid="stale">{ctx.stale}</p>
<button onclick={() => ctx.refresh()}>refresh</button>
<button onclick={() => ctx.loadClosed()}>closed</button>
