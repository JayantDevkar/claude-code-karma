<script lang="ts">
	import { onMount } from 'svelte';
	import { Info } from 'lucide-svelte';
	import { afterNavigate, goto } from '$app/navigation';
	import { page } from '$app/stores';
	import type { WorksResponse } from '$lib/api-types';
	import { API_BASE } from '$lib/config';
	import { commandPalette } from '$lib/stores/commandPalette';
	import { isTyping } from '$lib/utils/keyboard';
	import { keepAnswer, lastAnswer, setWorksCtx } from '$lib/utils/works-context';
	import { parentPath } from '$lib/utils/works-view';

	let { data, children } = $props();

	const params = $derived($page.params as Record<string, string | undefined>);
	const showClosed = $derived($page.url.searchParams.get('closed') === '1');

	const kept = lastAnswer();
	const keptClosed = kept?.works.some((w) => w.closed) ?? false;
	let res = $state<WorksResponse | null>(kept);
	let closedIn = $state(keptClosed);
	let settled = $state(false);
	let refreshing = $state(false);
	let stale = $state(false);
	let now = $state(Date.now());

	let wantAll = keptClosed;
	let sent = 0;
	let applied = 0;
	let inFlight = 0;
	/** The newest question whose answer, or failure, is known */
	let known = 0;
	let pendingEsc: ReturnType<typeof setTimeout> | undefined;
	const controller = new AbortController();

	function take(answer: WorksResponse) {
		res = answer;
		keepAnswer(answer);
	}

	function heard(mine: number, ok: boolean) {
		if (mine < known) return;
		known = mine;
		stale = !ok;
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
			if (!r.ok) {
				heard(mine, false);
				return false;
			}
			const answer: WorksResponse = await r.json();
			heard(mine, true);
			// An answer to a later question is already on screen
			if (mine < applied) return true;
			applied = mine;
			closedIn = all;
			take(answer);
			return true;
		} catch {
			// Keep what is on screen; the next poll tries again
			heard(mine, false);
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
		get stale() {
			return stale;
		},
		refresh,
		loadClosed,
		find: (key) => res?.works.find((w) => w.key === key) ?? null
	});

	/** Closed Works are asked for while all work shows them or a closed Work is open; null leaves it to loadClosed */
	const closedWanted = $derived.by((): boolean | null => {
		if (!params.key) return showClosed ? (closedIn ? true : null) : false;
		const work = res?.works.find((w) => w.key === params.key);
		return work ? !!work.closed : null;
	});

	$effect(() => {
		if (closedWanted !== null) wantAll = closedWanted;
	});

	$effect(() => {
		let live = true;
		data.works.then((answer) => {
			if (!live) return;
			settled = true;
			if (!answer || applied > 0) return;
			// Closed Works kept from an earlier visit stay on screen until a fresh answer that includes them
			if (wantAll) void ask(false);
			else {
				closedIn = false;
				take(answer);
			}
		});
		return () => {
			live = false;
		};
	});

	/** "/works/KEY/REPO" as a panel's links write it; "" for a path that is not a panel */
	function panelPath(pathname: string): string {
		const parts = pathname.split('/');
		return parts[1] === 'works' && parts[2] && parts[3] ? parts.slice(0, 4).join('/') : '';
	}

	/** What opened the open panel: its data-opener and the panel its link leads to; in memory only */
	let opener: { value: string; panel: string } | null = null;

	function onClick(event: MouseEvent) {
		if (!(event.target instanceof Element)) return;
		const node = event.target.closest<HTMLElement>('[data-opener]');
		if (!node) return;
		const link = node.closest<HTMLAnchorElement>('a[href]');
		opener = link
			? { value: node.dataset.opener ?? '', panel: panelPath(link.pathname) }
			: null;
	}

	// Runs after SvelteKit's own focus reset; Esc, the Back link, a crumb and browser Back all land here
	afterNavigate(({ from, to }) => {
		const back = opener;
		if (!to || !panelPath(to.url.pathname)) opener = null;
		const closed = from ? panelPath(from.url.pathname) : '';
		if (!closed || !to || to.url.pathname.replace(/\/+$/, '') !== parentPath(closed)) return;
		// The opener counts only for the panel it opened
		const fromOpener =
			back?.panel === closed
				? [...document.querySelectorAll<HTMLElement>('[data-opener]')].find(
						(el) => el.dataset.opener === back.value
					)
				: undefined;
		const node =
			fromOpener ??
			[...document.querySelectorAll<HTMLElement>('a[data-repo]')].find(
				(a) => a.dataset.repo === from?.params?.repo
			);
		node?.focus();
	});

	/** Up a layer */
	function goUp(up: string, keepScroll: boolean) {
		if (keepScroll) void goto(up, { noScroll: true });
		else void goto(up);
	}

	function onKeydown(event: KeyboardEvent) {
		if (event.key !== 'Escape' || event.defaultPrevented) return;
		// A repo or ticket drawer closes in one press, back to its Work
		const segs = $page.url.pathname.replace(/\/+$/, '').split('/');
		const up = segs.length > 3 ? segs.slice(0, 3).join('/') : parentPath($page.url.pathname);
		if (up === null || isTyping() || commandPalette.getIsOpen()) return;
		if (document.querySelector('[role="dialog"], [role="alertdialog"]')) return;
		// Leaving a repo or ticket panel keeps the window where it was, like the Back link
		const depth = $page.url.pathname.replace(/\/+$/, '').split('/').length;
		clearTimeout(pendingEsc);
		// Decided after every listener has run: within one key press, microtasks run between listeners
		pendingEsc = setTimeout(() => {
			if (!event.defaultPrevented) goUp(up, depth > 3);
		});
	}

	onMount(() => {
		const poll = setInterval(() => {
			if (inFlight === 0) void ask(false);
		}, 30_000);
		const ticker = setInterval(() => (now = Date.now()), 15_000);
		window.addEventListener('keydown', onKeydown);
		// Capture, so a handler that stops the click cannot hide it; Enter on a link fires a click too
		window.addEventListener('click', onClick, true);
		return () => {
			clearInterval(poll);
			clearInterval(ticker);
			clearTimeout(pendingEsc);
			window.removeEventListener('keydown', onKeydown);
			window.removeEventListener('click', onClick, true);
			controller.abort();
		};
	});
</script>

<div class="space-y-4">
	<!-- The page polls every 30 s; it only speaks up when a poll fails, and only off a Work, whose own header says it -->
	{#if stale && !params.key}
		<p role="status" class="flex items-center gap-3 text-sm text-[var(--warning)]">
			Couldn't refresh
			<button
				type="button"
				onclick={() => refresh()}
				disabled={refreshing}
				class="min-h-10 rounded-lg border border-[var(--border)] px-3 text-[13px] text-[var(--text-primary)] disabled:opacity-60"
				>{refreshing ? 'Trying…' : 'Retry'}</button
			>
		</p>
	{/if}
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
