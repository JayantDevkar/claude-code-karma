<script lang="ts">
	import { onMount } from 'svelte';
	import { Info } from 'lucide-svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/stores';
	import type { WorksResponse } from '$lib/api-types';
	import ZoomBar from '$lib/components/works/ZoomBar.svelte';
	import { API_BASE } from '$lib/config';
	import { commandPalette } from '$lib/stores/commandPalette';
	import { isTyping } from '$lib/utils/keyboard';
	import { keepAnswer, lastAnswer, setWorksCtx } from '$lib/utils/works-context';
	import { parentPath } from '$lib/utils/works-view';

	let { data, children } = $props();

	const params = $derived($page.params as Record<string, string | undefined>);

	const kept = lastAnswer();
	const keptClosed = kept?.works.some((w) => w.closed) ?? false;
	let res = $state<WorksResponse | null>(kept);
	let closedIn = $state(keptClosed);
	let settled = $state(false);
	let refreshing = $state(false);
	let now = $state(Date.now());

	let wantAll = keptClosed;
	let sent = 0;
	let applied = 0;
	let inFlight = 0;
	const controller = new AbortController();

	function take(answer: WorksResponse) {
		res = answer;
		keepAnswer(answer);
	}

	/** True when the API answered, even if a later answer was already on screen */
	async function ask(refresh: boolean): Promise<boolean> {
		const all = wantAll;
		const mine = ++sent;
		const search = new URLSearchParams();
		if (all) search.set('all', 'true');
		if (refresh) search.set('refresh', 'true');
		const query = search.toString();
		inFlight++;
		try {
			const r = await fetch(`${API_BASE}/works${query ? `?${query}` : ''}`, {
				signal: controller.signal
			});
			if (!r.ok) return false;
			const answer: WorksResponse = await r.json();
			// An answer to a later question is already on screen
			if (mine < applied) return true;
			applied = mine;
			closedIn = all;
			take(answer);
			return true;
		} catch {
			// Keep what is on screen; the next poll tries again
			return false;
		} finally {
			inFlight--;
		}
	}

	async function refresh(): Promise<void> {
		refreshing = true;
		await ask(true);
		refreshing = false;
	}

	async function loadClosed(): Promise<void> {
		const before = wantAll;
		wantAll = true;
		// A failed ask must not leave every later poll asking for closed Works too
		if (!(await ask(false))) wantAll = before;
	}

	setWorksCtx({
		get res() {
			return res;
		},
		get status() {
			return res ? 'ready' : settled ? 'down' : 'loading';
		},
		get joined() {
			return res?.source === 'local-agent';
		},
		get hasClosed() {
			return closedIn;
		},
		get now() {
			return now;
		},
		get refreshing() {
			return refreshing;
		},
		refresh,
		loadClosed,
		find: (key) => res?.works.find((w) => w.key === key) ?? null
	});

	$effect(() => {
		let live = true;
		data.works.then((answer) => {
			if (!live) return;
			settled = true;
			if (!answer || applied > 0) return;
			// Closed Works kept from an earlier visit stay on screen until a fresh answer that includes them
			if (wantAll) void ask(false);
			else take(answer);
		});
		return () => {
			live = false;
		};
	});

	function onKeydown(event: KeyboardEvent) {
		if (event.key !== 'Escape' || event.defaultPrevented) return;
		const up = parentPath($page.url.pathname);
		if (up === null || isTyping() || commandPalette.getIsOpen()) return;
		if (document.querySelector('[role="dialog"], [role="alertdialog"]')) return;
		// Leaving a repo or ticket panel keeps the window where it was, like the Back link
		const leaving = $page.url.pathname.replace(/\/+$/, '').split('/');
		if (leaving.length > 3) void goto(up, { noScroll: true });
		else void goto(up);
	}

	onMount(() => {
		const poll = setInterval(() => {
			if (inFlight === 0) void ask(false);
		}, 30_000);
		const tick = setInterval(() => (now = Date.now()), 15_000);
		// Added on mount, after the header and the dock have added theirs, so they can mark Esc handled first
		window.addEventListener('keydown', onKeydown);
		return () => {
			clearInterval(poll);
			clearInterval(tick);
			window.removeEventListener('keydown', onKeydown);
			controller.abort();
		};
	});
</script>

<div class="space-y-4">
	<ZoomBar workKey={params.key} repo={params.repo} ticket={params.ticket} />
	{#if res?.source === 'records' && res.detail}
		<div
			class="flex items-start gap-2 rounded-lg border border-[var(--warning)]/40 bg-[var(--warning-subtle)] px-3 py-2 text-sm text-[var(--text-primary)]"
		>
			<Info size={16} class="mt-0.5 shrink-0 text-[var(--warning)]" aria-hidden="true" />
			<span>{res.detail}</span>
		</div>
	{/if}
	{@render children()}
</div>
