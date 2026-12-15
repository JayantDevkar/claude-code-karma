<script lang="ts">
	import { tick, untrack } from 'svelte';
	import { ArrowLeft, ChevronLeft, Play, TriangleAlert, X } from 'lucide-svelte';
	import { afterNavigate, goto } from '$app/navigation';
	import { page } from '$app/stores';
	import DecisionList from '$lib/components/works/DecisionList.svelte';
	import DevLog from '$lib/components/works/DevLog.svelte';
	import SessionStrip from '$lib/components/works/SessionStrip.svelte';
	import StateChip from '$lib/components/works/StateChip.svelte';
	import StepList from '$lib/components/works/StepList.svelte';
	import WorkBrief from '$lib/components/works/WorkBrief.svelte';
	import WorkGate from '$lib/components/works/WorkGate.svelte';
	import {
		flagSession,
		sessionTicket,
		shortName,
		type MapPick
	} from '$lib/components/works/WorkLineMap.svelte';
	import WorkMap from '$lib/components/works/WorkMap.svelte';
	import WorkTickets from '$lib/components/works/WorkTickets.svelte';
	import { lastCommit } from '$lib/utils/works-chain';
	import { names, nowTicket, planSteps, shortTitle, spanWords } from '$lib/utils/works-plan';
	import type { DiaryFact, WorkActivity, WorkDiary } from '$lib/api-types';
	import { API_BASE } from '$lib/config';
	import { copyToClipboard } from '$lib/utils';
	import { getWorksCtx } from '$lib/utils/works-context';
	import { markSeen } from '$lib/utils/works-seen';
	import { ago, allNeeds, handoffs, leadName, repoHref, workHref } from '$lib/utils/works-view';

	let { children } = $props();

	const ctx = getWorksCtx();

	const params = $derived($page.params as Record<string, string | undefined>);
	const key = $derived(params.key ?? '');
	const repo = $derived(params.repo);
	const work = $derived(ctx.status === 'ready' ? ctx.find(key) : null);

	let closedPending = $state(false);
	/** The key for which loading closed Works failed */
	let failedFor = $state<string | null>(null);
	let panel = $state<HTMLElement | null>(null);

	async function loadClosed(forKey: string) {
		closedPending = true;
		try {
			await ctx.loadClosed();
			if (!ctx.hasClosed) failedFor = forKey;
		} finally {
			closedPending = false;
		}
	}

	$effect(() => {
		// closedPending is read here so a load that settles runs this again for the key now open
		if (ctx.status !== 'ready' || work || ctx.hasClosed || closedPending) return;
		const wanted = key;
		untrack(() => {
			if (failedFor !== wanted) void loadClosed(wanted);
		});
	});

	const gate = $derived.by((): 'loading' | 'down' | 'missing' | 'ok' => {
		const status = ctx.status;
		if (status !== 'ready') return status;
		if (work) return 'ok';
		if (ctx.hasClosed) return 'missing';
		return failedFor === key ? 'down' : 'loading';
	});

	// A boolean, so a poll that brings a new copy of the Work does not mark it again
	const found = $derived(!!work);

	$effect(() => {
		if (found) markSeen(key, new Date().toISOString());
	});

	type Params = Record<string, string | undefined>;

	// A repo or ticket opened from the map shows in the drawer: start it at its top, its heading focused
	afterNavigate(async ({ from, to }) => {
		const next = (to?.params ?? {}) as Params;
		if (!from || !next.repo) return;
		const before = (from.params ?? {}) as Params;
		if (before.key === next.key && before.repo === next.repo && before.ticket === next.ticket)
			return;
		await tick();
		if (!panel) return;
		panel.scrollTop = 0;
		const heading = panel.querySelector<HTMLElement>('h1, h2');
		if (!heading) return;
		if (!heading.hasAttribute('tabindex')) heading.tabIndex = -1;
		heading.focus({ preventScroll: true });
	});

	const safeUrl = $derived(!!work && /^https?:\/\//.test(work.url));
	const needs = $derived(work ? allNeeds([work]) : []);
	const devLog = $derived(work ? work.dev_log.map((e) => ({ ...e, work: work.key })) : []);
	const hands = $derived(work ? handoffs(work) : []);
	const lead = $derived(work ? leadName(work) : '');

	// The desk: the lead's questions, its handover, live activity and the diary
	const desk = $derived(work);
	let activity = $state<WorkActivity | null>(null);
	let diary = $state<WorkDiary | null>(null);

	async function getJson<T>(path: string): Promise<T | null> {
		try {
			const res = await fetch(`${API_BASE}${path}`);
			return res.ok ? ((await res.json()) as T) : null;
		} catch {
			return null;
		}
	}

	$effect(() => {
		if (!found) return;
		const k = key;
		let stop = false;
		const loadActivity = async () => {
			const a = await getJson<WorkActivity>(`/works/${encodeURIComponent(k)}/activity`);
			if (stop) return;
			activity = a;
		};
		void loadActivity();
		void getJson<WorkDiary>(`/works/${encodeURIComponent(k)}/diary`).then((d) => {
			if (!stop) diary = d;
		});
		const timer = setInterval(loadActivity, 10_000);
		return () => {
			stop = true;
			clearInterval(timer);
		};
	});

	const flagLines = $derived([
		...(desk?.flags?.lines ?? []),
		...(diary?.flags ?? []).map((text) => ({ kind: '', text }))
	]);

	const nameOf = (id: string) =>
		desk ? shortName(desk, desk.sessions.find((s) => s.id === id)?.name || id.slice(0, 8)) : id;
	const repoOf = (id: string) => desk?.sessions.find((s) => s.id === id)?.repo ?? '';
	const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
	const VERB: Record<string, string> = {
		question: 'asks you something',
		plan: 'wants its plan approved',
		permission: 'needs permission to run'
	};

	// Everything that waits on you, as one list: a stopped session blocks work, so it leads
	interface WaitItem {
		id: string;
		mark: 'signal' | 'ask' | 'send' | 'need';
		text: string;
		sub: string;
		mono: boolean;
		action: string;
		href?: string;
		copy?: string;
	}
	const waitItems = $derived.by((): WaitItem[] => {
		if (!desk) return [];
		const lines = desk.asks?.lines ?? [];
		const asker = desk.asks?.session ?? '';
		return [
			...(activity?.sessions ?? [])
				.filter((s) => s.waiting)
				.map((s) => ({
					id: `s:${s.session_id}`,
					mark: 'signal' as const,
					text: `${nameOf(s.session_id)} ${VERB[s.waiting!.kind] ?? 'waits on you'}`,
					sub: s.waiting!.text.replace(/^Run /, ''),
					mono: true,
					action: 'Go to session',
					href: `/s/${encodeURIComponent(s.session_id)}`
				})),
			...lines
				.filter((l) => l.sort === 'decide')
				.map((l) => ({
					id: `d:${l.n}`,
					mark: 'ask' as const,
					text: l.text,
					sub: l.pick ? `Lead's pick: ${l.pick}` : 'No pick: your call',
					mono: false,
					action: 'Answer',
					href: asker ? `/s/${encodeURIComponent(asker)}` : undefined
				})),
			...lines
				.filter((l) => l.sort === 'send')
				.map((l) => ({
					id: `m:${l.n}`,
					mark: 'send' as const,
					text: l.text,
					sub: l.to ? `To ${l.to}, draft ready` : 'Draft ready',
					mono: false,
					action: 'Copy draft',
					copy: l.draft || undefined
				})),
			...needs.map((n, i) => ({
				id: `n:${i}`,
				mark: 'need' as const,
				text: n.text,
				sub: n.word,
				mono: false,
				action: 'Open',
				href: n.href
			}))
		];
	});
	const waitCount = $derived(waitItems.length);

	const claimed = $derived(
		(desk?.steps ?? []).filter((s) => s.kind === 'check' && s.state === 'claimed')
	);
	const assumed = $derived((desk?.assumptions ?? []).filter((a) => a.state === 'not checked'));
	const running = $derived(
		(activity?.sessions ?? []).filter(
			(s) => !s.waiting && (s.status === 'active' || s.status === 'idle')
		)
	);
	const atMain = $derived(work ? work.tickets.filter((t) => t.reached === 'main').length : 0);

	const plan = $derived.by(() => {
		const h = desk?.handover;
		if (!h?.present) return { steps: [] as string[], who: '', at: '', newer: false };
		const newer = !!h.newer?.next.length;
		return {
			steps: newer ? h.newer!.next : h.next,
			who: (newer ? h.newer!.who : h.who) || 'the lead',
			at: newer ? h.newer!.at : h.at,
			newer
		};
	});
	const rules = $derived(desk?.handover?.rules ?? []);
	const notes = $derived(
		(desk?.asks?.lines ?? []).filter((l) => l.sort !== 'decide' && l.sort !== 'send')
	);
	const left = $derived(diary?.read ? diary.left : []);
	const done = $derived(diary?.read ? diary.done : []);

	const leadWords = $derived.by(() => {
		const state = desk?.lead_state;
		if (!state) return '';
		return state === 'not running' ? 'stopped' : state === 'state unknown' ? '' : `is ${state}`;
	});

	// A claim, split where the record answers it: "X said Y; Z" reads as said Y, record shows Z
	const said = (text: string) => text.split(';')[0].trim();
	/** "eng-100-exporter said “x” at 18:04" → who said it, and what */
	const speaker = (text: string) => {
		const m = said(text).match(/^(\S+) said (.+)$/);
		return m && desk
			? { who: `${shortName(desk, m[1])} said`, what: m[2] }
			: { who: 'It said', what: said(text) };
	};
	const shows = (text: string) => {
		const rest = text.split(';').slice(1).join(';').trim();
		return rest
			? rest[0].toUpperCase() + rest.slice(1)
			: 'Nothing in git or the transcript backs it';
	};
	/** What the diary did record on the subject of a claim */
	const KIN: Record<string, string[]> = { tests: ['tests'], push: ['push', 'commit'] };
	const related = (kind: string): DiaryFact[] =>
		done.filter((f) => (KIN[kind] ?? []).includes(f.kind)).slice(0, 3);

	// Continue: the lead is not running, so start it again in its folder
	let continueStatus = $state('');
	let continueBusy = $state(false);
	async function continueWork() {
		if (!desk) return;
		continueBusy = true;
		try {
			const res = await fetch(
				`${API_BASE}/works/${encodeURIComponent(desk.key)}/continue-in-terminal`,
				{ method: 'POST', headers: { 'X-Karma-Works': '1' } }
			);
			const body = await res.json().catch(() => null);
			continueStatus =
				body?.detail ?? (res.ok ? 'Opened' : `Could not continue (${res.status})`);
		} finally {
			continueBusy = false;
		}
	}

	let copied = $state('');
	async function copy(id: string, text: string) {
		if (await copyToClipboard(text)) {
			copied = id;
			setTimeout(() => (copied = copied === id ? '' : copied), 2500);
		}
	}

	// The drawer: one question at a time; a repo or ticket route shows there too
	type Detail = MapPick | { type: 'waiting' | 'trust' | 'next' | 'record' };
	let detail = $state<Detail | null>(null);
	let opener: HTMLElement | null = null;
	let drawer = $state<HTMLElement | null>(null);
	const routeOpen = $derived(!!repo);

	async function show(next: Detail) {
		opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
		if (routeOpen && work) await goto(workHref(work), { noScroll: true });
		detail = next;
		await tick();
		if (drawer) drawer.scrollTop = 0;
		drawer?.querySelector<HTMLElement>('[data-drawer-title]')?.focus({ preventScroll: true });
	}

	function hide() {
		detail = null;
		opener?.focus({ preventScroll: true });
		opener = null;
	}

	// A repo or ticket route takes the drawer; a detail left open under it would catch its Escape
	$effect(() => {
		if (routeOpen) untrack(() => (detail = null));
	});

	$effect(() => {
		if (!detail) return;
		const onKey = (event: KeyboardEvent) => {
			if (event.key !== 'Escape') return;
			// The Works layout reads this before it goes up a layer
			event.preventDefault();
			hide();
		};
		window.addEventListener('keydown', onKey);
		return () => window.removeEventListener('keydown', onKey);
	});

	const pickedSession = $derived.by(() => {
		const d = detail;
		return d?.type === 'session'
			? ((activity?.sessions ?? []).find((s) => s.session_id === d.id) ?? null)
			: null;
	});
	const pickedFlag = $derived(detail?.type === 'flag' ? (flagLines[detail.index] ?? null) : null);
	const pickedClaim = $derived.by(() => {
		const d = detail;
		return d?.type === 'claim' ? (claimed.find((c) => c.id === d.id) ?? null) : null;
	});

	// Brief and record: one section at a time
	const TABS = ['Brief', 'Sessions', 'Repos', 'Decisions'] as const;
	let tab = $state<(typeof TABS)[number]>('Brief');

	const rowBtn =
		'inline-flex min-h-10 shrink-0 items-center rounded-lg border border-[var(--border)] bg-[var(--bg-base)] px-3 text-[13px] font-medium text-[var(--text-primary)] hover:border-[var(--text-secondary)]';
	const mainBtn =
		'inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-[var(--text-primary)] px-4 text-sm font-semibold text-[var(--bg-base)] hover:opacity-90';
	const sideBtn =
		'inline-flex min-h-11 items-center justify-center rounded-lg border border-[var(--border)] px-4 text-sm text-[var(--text-primary)] hover:border-[var(--text-secondary)]';
	const label = 'text-[13px] text-[var(--text-secondary)]';
	const mainBtnSm =
		'inline-flex min-h-9 items-center rounded-lg bg-[var(--text-primary)] px-3 text-[13px] font-medium text-[var(--bg-base)] hover:opacity-90';
	const sideBtnSm =
		'inline-flex min-h-9 items-center rounded-lg border border-[var(--border)] px-3 text-[13px] text-[var(--text-primary)] hover:border-[var(--text-secondary)]';

	// The ticket being built now, told at the top
	const hero = $derived(desk ? nowTicket(desk) : null);
	const heroLast = $derived(hero ? lastCommit(hero) : null);
	const heroQuiet = $derived(!!heroLast && (ctx.now - Date.parse(heroLast.at)) / 3.6e6 >= 6);
	/** The wrap-up's line for it, and a newer note's line when there is one */
	const heroStep = $derived(
		hero && desk?.handover?.present
			? (desk.handover.next.find((st) => names(st, hero.key)) ?? '')
			: ''
	);
	const heroLatest = $derived(
		hero && desk?.handover?.newer
			? (desk.handover.newer.next.find((st) => names(st, hero.key)) ?? '')
			: ''
	);
	/** Every session of the Work in the order it came, the lead last */
	const relay = $derived(
		desk ? [...new Set(desk.sessions.map((x) => shortName(desk, x.name)).filter(Boolean))] : []
	);
	const heroStats = $derived.by(() => {
		if (!hero) return [];
		const who = new Set(hero.commits.map((c) => c.who || c.session).filter(Boolean));
		return [
			{ value: String(hero.commit_count), label: `commits on ${hero.key}`, warn: false },
			{
				value: String(who.size || '0'),
				label: who.size === 1 ? 'session worked it' : 'sessions worked it',
				warn: false
			},
			{
				value: heroLast ? ago(heroLast.at, ctx.now).replace(' ago', '') : 'none',
				label: 'since the last commit',
				warn: heroQuiet
			}
		];
	});
	const headline = $derived.by(() => {
		if (!work) return '';
		const span = spanWords(work);
		return `${atMain} of ${work.tickets.length} tickets done, by ${plural(work.sessions.length, 'session', 'sessions')}${span ? ` in ${span}` : ''}`;
	});

	// What waits on you opens in place, like a cloud from the button
	let needsOpen = $state(false);
	let needsBtn = $state<HTMLElement | null>(null);
	let needsCard = $state<HTMLElement | null>(null);
	const needsWords = $derived(
		waitItems[0]?.mark === 'ask' && waitCount === 1
			? 'The lead stopped to ask you something'
			: waitItems[0]?.mark === 'signal'
				? `A session is stopped, waiting on you${waitCount > 1 ? `, and ${waitCount - 1} more` : ''}`
				: `${plural(waitCount, 'thing waits', 'things wait')} on you`
	);
	function closeNeeds() {
		needsOpen = false;
		needsBtn?.focus();
	}
	$effect(() => {
		if (!needsOpen) return;
		const onKey = (e: KeyboardEvent) => {
			if (e.key !== 'Escape') return;
			e.preventDefault();
			closeNeeds();
		};
		const onDown = (e: PointerEvent) => {
			const t = e.target as Node;
			if (!needsCard?.contains(t) && !needsBtn?.contains(t)) needsOpen = false;
		};
		window.addEventListener('keydown', onKey, true);
		window.addEventListener('pointerdown', onDown, true);
		return () => {
			window.removeEventListener('keydown', onKey, true);
			window.removeEventListener('pointerdown', onDown, true);
		};
	});

	/** Trust in four lines; each opens what it counts */
	const trustRows = $derived.by(() => {
		const rows: {
			id: string;
			tone: 'bad' | 'warn' | 'ok';
			text: string;
			action: string;
			act: () => void;
		}[] = [];
		const trust = () => show({ type: 'trust' });
		rows.push(
			flagLines.length
				? {
						id: 'flags',
						tone: 'bad',
						text: `${plural(flagLines.length, 'claim', 'claims')} the record doesn't back`,
						action: 'See',
						act: trust
					}
				: {
						id: 'flags',
						tone: 'ok',
						text: 'No claim the record contradicts',
						action: 'Open',
						act: trust
					}
		);
		if (claimed.length)
			rows.push({
				id: 'claimed',
				tone: 'warn',
				text: plural(claimed.length, 'check claimed, no proof', 'checks claimed, no proof'),
				action: 'See',
				act: trust
			});
		const all = desk?.assumptions.length ?? 0;
		if (all)
			rows.push({
				id: 'assumed',
				tone: assumed.length ? 'warn' : 'ok',
				text: assumed.length
					? `${assumed.length} of ${all} assumptions not checked`
					: `All ${all} assumptions checked`,
				action: 'See',
				act: trust
			});
		rows.push(
			left.length
				? {
						id: 'left',
						tone: 'warn',
						text: `${plural(left.length, 'thing', 'things')} left behind`,
						action: copied === 'fixes' ? 'Copied' : 'Copy the fix',
						act: () =>
							copy(
								'fixes',
								left
									.map((l) => l.remedy)
									.filter(Boolean)
									.join('\n')
							)
					}
				: {
						id: 'left',
						tone: 'ok',
						text: diary?.read ? 'Nothing left behind' : 'Leftovers not read yet',
						action: '',
						act: () => {}
					}
		);
		return rows;
	});
</script>

{#snippet mark(m: WaitItem['mark'])}
	<span class="mt-1.5 flex h-3 w-3 shrink-0 items-center justify-center" aria-hidden="true">
		{#if m === 'signal'}
			<span class="h-2.5 w-2.5 rounded-full bg-[var(--error)]"></span>
		{:else if m === 'ask'}
			<span class="text-[13px] leading-none font-bold text-[var(--text-secondary)]">?</span>
		{:else}
			<span class="h-1.5 w-1.5 rounded-full bg-[var(--text-secondary)]"></span>
		{/if}
	</span>
{/snippet}

{#snippet waitRow(item: WaitItem)}
	<li class="flex items-start gap-3 py-3">
		{@render mark(item.mark)}
		<div class="min-w-0 flex-1">
			<p class="text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]">{item.text}</p>
			<p
				class="mt-0.5 truncate text-xs text-[var(--text-secondary)] {item.mono
					? 'font-mono'
					: ''}"
				title={item.sub}
			>
				{item.sub}
			</p>
		</div>
		{#if item.href}
			<a href={item.href} class={rowBtn}>{item.action}</a>
		{:else if item.copy}
			<button type="button" onclick={() => copy(item.id, item.copy!)} class={rowBtn}
				>{copied === item.id ? 'Copied' : item.action}</button
			>
		{/if}
	</li>
{/snippet}

{#snippet frame(kind: string, dot: string, title: string)}
	<div class="flex items-center gap-2">
		<span class="h-2 w-2 rounded-full {dot}" aria-hidden="true"></span>
		<p class={label}>{kind}</p>
		<button
			type="button"
			onclick={hide}
			aria-label="Close"
			class="ml-auto flex h-10 w-10 items-center justify-center rounded-lg text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
			><X size={18} aria-hidden="true" /></button
		>
	</div>
	<h2
		data-drawer-title
		tabindex="-1"
		class="-mt-1 text-xl leading-snug font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere] focus:outline-none"
	>
		{title}
	</h2>
{/snippet}

{#snippet saidShows(a: string, b: string, who = 'It said')}
	<div
		class="grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--border)]"
	>
		<div class="bg-[var(--bg-base)] p-3.5">
			<p class={label}>{who}</p>
			<p class="mt-1 text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]">{a}</p>
		</div>
		<div class="bg-[var(--bg-base)] p-3.5">
			<p class={label}>The record shows</p>
			<p class="mt-1 text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]">{b}</p>
		</div>
	</div>
{/snippet}

{#snippet fact(f: DiaryFact)}
	<li class="grid grid-cols-[0.75rem_minmax(0,1fr)_auto] items-baseline gap-x-2.5 py-1.5 text-sm">
		<span
			class="h-2 w-2 rounded-full {f.ok === false
				? 'bg-[var(--error)]'
				: f.ok
					? 'bg-[var(--text-primary)]'
					: 'bg-[var(--border)]'}"
			aria-hidden="true"
		></span>
		<span class="text-[var(--text-primary)] [overflow-wrap:anywhere]"
			>{f.text}{#if f.ok === false}<span class="text-[var(--error)]">, failed</span
				>{/if}</span
		>
		<span class="text-xs text-[var(--text-secondary)] tabular-nums">{ago(f.at, ctx.now)}</span>
	</li>
{/snippet}

<WorkGate status={gate} workKey={key}>
	{#if work && desk}
		<!-- Wider than the app's reading column: the cockpit is a board, not an article -->
		<div
			class="min-[1100px]:ml-[calc(50%-min(700px,50vw-1.5rem))] min-[1100px]:w-[min(1400px,calc(100vw-3rem))]"
		>
			<header
				class="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-[var(--border)] pb-4"
			>
				<a
					href="/works"
					class="inline-flex min-h-11 items-center gap-1 text-sm text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
					><ChevronLeft size={16} aria-hidden="true" />Works</a
				>
				<span class="h-6 w-px bg-[var(--border)] max-sm:hidden" aria-hidden="true"></span>
				<h1
					class="flex min-w-0 flex-wrap items-baseline gap-x-3 text-lg font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere] max-sm:-mt-2 max-sm:w-full"
				>
					{#if safeUrl}
						<a
							href={work.url}
							target="_blank"
							rel="noopener noreferrer"
							class="font-mono text-sm font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:underline"
							>{work.key}</a
						>
					{:else}
						<span class="font-mono text-sm font-medium text-[var(--text-secondary)]"
							>{work.key}</span
						>
					{/if}
					{work.title}
				</h1>
				<p class="text-[13px] text-[var(--text-secondary)] max-sm:-mt-2 max-sm:w-full">
					{headline}
				</p>
				{#if work.closed}
					<StateChip tone="idle" label="Closed {work.closed}" />
				{/if}
				<p class="text-[13px] text-[var(--text-secondary)] max-sm:-mt-2 max-sm:w-full">
					{#if lead}
						Lead {#if work.lead_session_ref}<a
								href="/s/{encodeURIComponent(work.lead_session)}"
								class="font-semibold text-[var(--text-primary)] hover:underline"
								>{lead}</a
							>{:else}<b class="font-semibold text-[var(--text-primary)]">{lead}</b
							>{/if}
						{leadWords}
					{:else}
						No lead recorded
					{/if}
				</p>
				<div class="ml-auto flex items-center gap-3 max-sm:hidden">
					{#if work.problems.length}
						<button
							type="button"
							onclick={() => show({ type: 'record' })}
							class="inline-flex min-h-10 items-center gap-1.5 text-[13px] text-[var(--warning)] hover:underline"
							><TriangleAlert size={14} aria-hidden="true" />{plural(
								work.problems.length,
								'problem',
								'problems'
							)} reading it</button
						>
					{/if}
					<button
						type="button"
						onclick={() => show({ type: 'record' })}
						class="inline-flex min-h-10 items-center rounded-lg px-2 text-[13px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
						>Brief and record</button
					>
					{#if ctx.stale}
						<span role="status" class="text-[13px] text-[var(--warning)]"
							>Couldn't refresh</span
						>
						<button
							type="button"
							onclick={() => ctx.refresh()}
							disabled={ctx.refreshing}
							class="min-h-10 rounded-lg border border-[var(--border)] px-3 text-[13px] text-[var(--text-primary)] disabled:opacity-60"
							>{ctx.refreshing ? 'Trying…' : 'Retry'}</button
						>
					{:else}
						<span
							class="inline-flex items-center gap-1.5 text-[13px] text-[var(--text-secondary)]"
							title="Checks every 30 seconds; live sessions every 10"
							><span class="h-2 w-2 rounded-full bg-[var(--success)]"
							></span>Live</span
						>
					{/if}
					{#if desk.can_continue}
						<button
							type="button"
							onclick={continueWork}
							disabled={continueBusy}
							class="inline-flex min-h-10 items-center gap-2 rounded-lg bg-[var(--accent)] px-4 text-sm font-semibold whitespace-nowrap text-[var(--bg-base)] hover:brightness-110 disabled:opacity-60"
							><Play size={14} fill="currentColor" aria-hidden="true" />{continueBusy
								? 'Opening…'
								: 'Continue this Work'}</button
						>
					{/if}
				</div>
				{#if continueStatus}
					<p
						aria-live="polite"
						class="w-full text-right text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]"
					>
						{continueStatus}
					</p>
				{/if}
			</header>

			<!-- What is being built now, then every ticket by order or by plan -->
			<div class="flex flex-col gap-10">
				<div class="grid grid-cols-1 gap-4 min-[1100px]:grid-cols-[3fr_2fr]">
					<section
						aria-labelledby="now-h"
						class="relative flex min-w-0 flex-col gap-4 rounded-2xl bg-[var(--bg-subtle)] p-5 sm:p-6"
					>
						{#if hero}
							<p
								class="flex items-center gap-2 text-[13px] text-[var(--text-secondary)]"
							>
								<span
									class="h-2 w-2 rounded-full {heroQuiet
										? 'bg-[var(--warning)]'
										: 'bg-[var(--success)]'}"
									aria-hidden="true"
								></span>Now
							</p>
							<div class="-mt-2">
								<h2
									id="now-h"
									class="text-2xl leading-tight font-semibold text-[var(--text-primary)]"
								>
									<span
										class="font-mono text-base font-medium text-[var(--text-secondary)]"
										>{hero.key}</span
									>
									{shortTitle(hero.title)}
								</h2>
								{#if heroStep}
									<p
										class="mt-2 line-clamp-4 max-w-[62ch] text-[15px] text-[var(--text-primary)]"
										title={heroStep}
									>
										{heroStep}
									</p>
								{/if}
								{#if heroLatest}
									<p
										class="mt-2 max-w-[62ch] text-sm text-[var(--text-secondary)]"
									>
										Latest from {plan.who}: {heroLatest}
									</p>
								{/if}
								{#if relay.length}
									<p class="mt-3 text-[13px] text-[var(--text-secondary)]">
										Sessions so far:

										{#each relay as r, i (r)}{#if i}{' → '}{/if}<span
												class="font-mono {r === lead
													? 'font-semibold text-[var(--text-primary)]'
													: ''}">{r}{r === lead ? ' (lead)' : ''}</span
											>{/each}
									</p>
								{/if}
							</div>
							<dl class="grid grid-cols-3 gap-3 border-t border-[var(--border)] pt-4">
								{#each heroStats as st (st.label)}
									<div class="flex flex-col-reverse">
										<dt class="mt-1 text-[13px] text-[var(--text-secondary)]">
											{st.label}
										</dt>
										<dd
											class="text-[22px] leading-none font-semibold tabular-nums {st.warn
												? 'text-[var(--warning)]'
												: 'text-[var(--text-primary)]'}"
										>
											{st.value}
										</dd>
									</div>
								{/each}
							</dl>
						{:else}
							<p class="text-[13px] text-[var(--text-secondary)]">Now</p>
							<h2
								id="now-h"
								class="-mt-2 text-xl font-semibold text-[var(--text-primary)]"
							>
								Nothing is being built
							</h2>
							{#if plan.steps.length}
								<p class="text-[15px] text-[var(--text-primary)]">
									Next: {plan.steps[0]}
								</p>
							{/if}
						{/if}

						{#if waitCount}
							<div class="relative">
								<button
									type="button"
									bind:this={needsBtn}
									aria-haspopup="dialog"
									aria-expanded={needsOpen}
									onclick={() => (needsOpen = !needsOpen)}
									class="flex min-h-12 w-full items-center gap-3 rounded-xl border border-[var(--warning)]/50 bg-[var(--warning-subtle)] px-4 text-left text-sm text-[var(--text-primary)] hover:border-[var(--warning)]"
								>
									<span
										class="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[var(--warning)] text-xs font-bold text-[var(--bg-base)]"
										aria-hidden="true">{waitCount}</span
									>
									<span class="min-w-0 flex-1">{needsWords}</span>
									<span class="shrink-0 font-medium"
										>{needsOpen ? 'Close' : 'See'}</span
									>
								</button>
								{#if needsOpen}
									<div
										bind:this={needsCard}
										role="dialog"
										aria-label="What waits on you"
										class="needs-cloud absolute top-[calc(100%+10px)] left-0 z-30 w-full max-w-[520px] rounded-xl border border-[var(--border)] bg-[var(--bg-base)] p-4 shadow-[var(--cloud-shadow)]"
									>
										<span
											aria-hidden="true"
											class="absolute -top-[6px] left-6 h-2.5 w-2.5 rotate-45 border-t border-l border-[var(--border)] bg-[var(--bg-base)]"
										></span>
										<ul class="divide-y divide-[var(--border)]">
											{#each waitItems.slice(0, 3) as item (item.id)}
												<li class="py-3 first:pt-0">
													<p
														class="text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]"
													>
														{item.text}
													</p>
													<p
														class="mt-1 text-xs text-[var(--text-secondary)] {item.mono
															? 'font-mono'
															: ''}"
													>
														{item.sub}
													</p>
													<div class="mt-3 flex flex-wrap gap-2">
														{#if item.href}
															<a href={item.href} class={mainBtnSm}
																>{item.action === 'Answer'
																	? 'Answer in the lead’s session'
																	: item.action}</a
															>
														{/if}
														{#if item.copy}
															<button
																type="button"
																onclick={() =>
																	copy(item.id, item.copy!)}
																class={mainBtnSm}
																>{copied === item.id
																	? 'Copied'
																	: item.action}</button
															>
														{/if}
														<button
															type="button"
															onclick={() =>
																copy(`q:${item.id}`, item.text)}
															class={sideBtnSm}
															>{copied === `q:${item.id}`
																? 'Copied'
																: 'Copy the question'}</button
														>
														<button
															type="button"
															onclick={() => closeNeeds()}
															class="min-h-9 px-2 text-[13px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
															>Later</button
														>
													</div>
												</li>
											{/each}
										</ul>
										{#if waitCount > 3}
											<button
												type="button"
												onclick={() => {
													needsOpen = false;
													show({ type: 'waiting' });
												}}
												class="mt-2 min-h-9 text-[13px] text-[var(--text-primary)] underline-offset-2 hover:underline"
												>All {waitCount}</button
											>
										{/if}
									</div>
								{/if}
							</div>
						{:else}
							<p class="text-sm text-[var(--text-secondary)]">
								Nothing waits on you.
							</p>
						{/if}
					</section>

					<section
						aria-labelledby="trust-h"
						class="flex min-w-0 flex-col rounded-2xl border border-[var(--border)] p-5 sm:p-6"
					>
						<h2
							id="trust-h"
							class="text-[15px] font-semibold text-[var(--text-primary)]"
						>
							Can you trust it?
						</h2>
						<ul class="mt-2 divide-y divide-[var(--border)]">
							{#each trustRows as r (r.id)}
								<li>
									<button
										type="button"
										onclick={r.act}
										class="flex min-h-12 w-full items-center gap-3 py-2 text-left text-sm hover:bg-[var(--bg-subtle)]"
									>
										<span
											class="h-2 w-2 shrink-0 rounded-full {r.tone === 'bad'
												? 'bg-[var(--error)]'
												: r.tone === 'warn'
													? 'bg-[var(--warning)]'
													: 'bg-[var(--border-hover)]'}"
											aria-hidden="true"
										></span>
										<span
											class="min-w-0 flex-1 {r.tone === 'bad'
												? 'text-[var(--error)]'
												: 'text-[var(--text-primary)]'}">{r.text}</span
										>
										<span
											class="shrink-0 text-[13px] text-[var(--text-secondary)]"
											>{r.action}</span
										>
									</button>
								</li>
							{/each}
						</ul>
						{#if plan.steps.length}
							<p class="mt-auto pt-4 text-[13px] text-[var(--text-secondary)]">
								Plan from {plan.who}'s {plan.newer
									? 'newer note'
									: 'wrap-up'}{plan.at ? `, ${ago(plan.at, ctx.now)}` : ''}.
								<button
									type="button"
									onclick={() => show({ type: 'next' })}
									class="inline-flex min-h-10 items-center text-[var(--text-primary)] underline-offset-2 hover:underline"
									>Read it</button
								>
							</p>
						{/if}
					</section>
				</div>

				<WorkTickets work={desk} now={ctx.now} heroKey={hero?.key ?? ''} />
			</div>

			<!-- Phone: the header actions sit below, in reach of a thumb -->
			<div class="mt-4 flex flex-wrap items-center gap-3 sm:hidden">
				{#if desk.can_continue}
					<button
						type="button"
						onclick={continueWork}
						class="inline-flex min-h-11 flex-1 items-center justify-center gap-2 rounded-lg bg-[var(--accent)] px-4 text-sm font-semibold whitespace-nowrap text-[var(--bg-base)]"
						><Play size={14} fill="currentColor" aria-hidden="true" />Continue this Work</button
					>
				{/if}
				<button
					type="button"
					onclick={() => show({ type: 'record' })}
					class="min-h-11 rounded-lg border border-[var(--border)] px-4 text-sm text-[var(--text-primary)]"
					>Brief and record</button
				>
			</div>
		</div>

		{#if routeOpen || detail}
			<!-- The page steps back while a drawer is open; a click on it closes the drawer -->
			<button
				type="button"
				tabindex="-1"
				aria-label="Close the panel"
				onclick={() => (routeOpen ? goto(workHref(work), { noScroll: true }) : hide())}
				class="scrim fixed inset-x-0 top-14 bottom-0 z-30 cursor-default bg-[var(--scrim)]"
			></button>
			<aside
				bind:this={drawer}
				aria-label={routeOpen
					? `${[repo, params.ticket].filter(Boolean).join(' ')} in ${work.key}`
					: 'Details'}
				class="fixed top-14 right-0 bottom-0 z-40 flex w-full flex-col overflow-y-auto border-l border-[var(--border)] bg-[var(--bg-base)] p-6 shadow-[var(--drawer-shadow)] sm:w-[min(480px,100vw)]"
			>
				{#if routeOpen}
					<div bind:this={panel} class="space-y-3">
						<a
							href={workHref(work)}
							data-sveltekit-noscroll
							class="inline-flex min-h-10 items-center gap-1.5 text-sm text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
						>
							<ArrowLeft size={14} aria-hidden="true" />
							Close
						</a>
						{@render children()}
					</div>
				{:else if detail}
					<div class="flex flex-col gap-4">
						{#if detail.type === 'session' && pickedSession}
							{@const id = pickedSession.session_id}
							{@const ticket = sessionTicket(desk, id)}
							{#if pickedSession.waiting}
								{@render frame(
									'Waiting on you',
									'bg-[var(--error)]',
									`${nameOf(id)} ${VERB[pickedSession.waiting.kind] ?? 'waits on you'}`
								)}
								{#if pickedSession.waiting.text}
									<p
										class="rounded-lg bg-[var(--command-bg)] px-3.5 py-3 font-mono text-[13px] text-[var(--command-fg)] [overflow-wrap:anywhere]"
									>
										{pickedSession.waiting.text.replace(/^Run /, '')}
									</p>
								{/if}
								<div class="grid grid-cols-2 gap-2">
									<a href="/s/{encodeURIComponent(id)}" class={mainBtn}
										>Go to session</a
									>
									{#if pickedSession.waiting.text}
										<button
											type="button"
											onclick={() =>
												copy(
													'cmd',
													pickedSession!.waiting!.text.replace(
														/^Run /,
														''
													)
												)}
											class={sideBtn}
											>{copied === 'cmd' ? 'Copied' : 'Copy command'}</button
										>
									{/if}
								</div>
								<p class={label}>
									Waiting {ago(pickedSession.updated_at, ctx.now).replace(
										' ago',
										''
									) || 'a moment'}{#if ticket}, on {ticket}{/if}{#if repoOf(id)},
										in {repoOf(id)}{/if}. Karma can't answer for it; allow it in
									the session.
								</p>
							{:else}
								{@render frame('Running', 'bg-[var(--success)]', `${nameOf(id)}`)}
								<p class="text-[15px] text-[var(--text-primary)]">
									{pickedSession.doing || 'Working'}
								</p>
								{#if pickedSession.agents.length}
									<ul
										class="space-y-1.5 border-l-2 border-[var(--border)] pl-3.5"
									>
										{#each pickedSession.agents as a (a.agent_id)}
											<li class="text-sm text-[var(--text-primary)]">
												<span class="font-medium">{a.name || a.type}</span>
												<span class="text-[var(--text-secondary)]"
													>{a.doing || a.status}</span
												>
											</li>
										{/each}
									</ul>
								{/if}
								<a href="/s/{encodeURIComponent(id)}" class={mainBtn}
									>Go to session</a
								>
								<p class={label}>
									Last moved {ago(pickedSession.updated_at, ctx.now) ||
										'just now'}{#if ticket}, on
										{ticket}{/if}.
								</p>
							{/if}
						{:else if detail.type === 'flag' && pickedFlag}
							{@const who = flagSession(desk, pickedFlag.text)}
							{@const facts = related(pickedFlag.kind)}
							{@render frame(
								'Not backed by the record',
								'bg-[var(--error)]',
								pickedFlag.kind === 'tests'
									? 'The tests were never run'
									: pickedFlag.kind === 'push'
										? 'The push never reached origin'
										: 'A claim the record doesn’t back'
							)}
							{@const sp = speaker(pickedFlag.text)}
							{@render saidShows(sp.what, shows(pickedFlag.text), sp.who)}
							<div class="grid grid-cols-2 gap-2">
								{#if who}
									<a href="/s/{encodeURIComponent(who)}" class={mainBtn}
										>Ask it in the session</a
									>
								{/if}
								<button
									type="button"
									onclick={() => show({ type: 'trust' })}
									class={sideBtn}>Every claim</button
								>
							</div>
							{#if facts.length}
								<div>
									<p class={label}>What the record does show</p>
									<ul class="mt-1">
										{#each facts as f, i (i)}{@render fact(f)}{/each}
									</ul>
								</div>
							{/if}
						{:else if detail.type === 'claim' && pickedClaim}
							{@render frame(
								'Claimed, not proven',
								'bg-[var(--warning)]',
								pickedClaim.text
							)}
							{@render saidShows(
								pickedClaim.claim_how || 'The lead marked it met',
								pickedClaim.evidence || 'Nothing recorded backs it yet'
							)}
							<a href="/s/{encodeURIComponent(desk.lead_session)}" class={mainBtn}
								>Ask the lead for proof</a
							>
						{:else if detail.type === 'waiting'}
							{@render frame(
								'Waiting on you',
								waitCount ? 'bg-[var(--warning)]' : 'bg-[var(--border)]',
								waitCount
									? `${plural(waitCount, 'thing', 'things')}, blocking first`
									: 'Nothing'
							)}
							<ul class="-mt-2 divide-y divide-[var(--border)]">
								{#each waitItems as item (item.id)}{@render waitRow(item)}{/each}
							</ul>
						{:else if detail.type === 'trust'}
							{@render frame(
								'Can you trust it?',
								flagLines.length ? 'bg-[var(--error)]' : 'bg-[var(--border)]',
								flagLines.length
									? `${plural(flagLines.length, 'claim isn’t', 'claims aren’t')} backed`
									: 'Nothing the record contradicts'
							)}
							<ul
								class="-mt-1 divide-y divide-[var(--border)] border-y border-[var(--border)]"
							>
								{#each flagLines as f, i (i)}
									<li>
										<button
											type="button"
											onclick={() => show({ type: 'flag', index: i })}
											class="flex min-h-12 w-full items-center gap-3 py-2 text-left text-sm text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
										>
											<span
												class="w-3 text-center text-xs font-bold text-[var(--error)]"
												>✕</span
											>
											<span class="min-w-0 flex-1 truncate"
												>{said(f.text)}</span
											>
										</button>
									</li>
								{/each}
								{#each claimed as c (c.id)}
									<li>
										<button
											type="button"
											onclick={() => show({ type: 'claim', id: c.id })}
											class="flex min-h-12 w-full items-center gap-3 py-2 text-left text-sm text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
										>
											<span
												class="h-2.5 w-2.5 rounded-full border-2 border-dashed border-[var(--warning)]"
											></span>
											<span class="min-w-0 flex-1 truncate">{c.text}</span>
											<span class={label}>claimed</span>
										</button>
									</li>
								{/each}
								{#each assumed as a (a.key)}
									<li
										class="flex min-h-12 items-center gap-3 py-2 text-sm text-[var(--text-primary)]"
									>
										<span
											class="h-2.5 w-2.5 rounded-full border-2 border-[var(--warning)]"
										></span>
										<span class="min-w-0 flex-1">{a.text}</span>
										<span class={label}>assumed</span>
									</li>
								{/each}
							</ul>
							{#if done.length}
								<details class="group">
									<summary
										class="flex min-h-10 cursor-pointer items-center text-sm text-[var(--text-secondary)] hover:text-[var(--text-primary)] focus-visible:rounded focus-visible:outline-2 focus-visible:outline-[var(--accent)]"
									>
										What actually happened, newest first
									</summary>
									<ul class="mt-1">
										{#each done as f, i (i)}{@render fact(f)}{/each}
									</ul>
								</details>
							{/if}
						{:else if detail.type === 'next'}
							{@render frame(
								plan.newer ? `Newer plan by ${plan.who}` : `Wrap-up by ${plan.who}`,
								'bg-[var(--accent)]',
								plan.steps[0] ?? 'No handover yet'
							)}
							{#if desk.can_continue}
								<button type="button" onclick={continueWork} class={mainBtn}
									><Play
										size={14}
										fill="currentColor"
										aria-hidden="true"
									/>Continue this Work</button
								>
							{/if}
							{#if plan.steps.length > 1}
								<ol class="space-y-1.5 text-sm text-[var(--text-primary)]">
									{#each plan.steps.slice(1) as step, i (i)}
										<li class="flex gap-2.5">
											<span class="text-[var(--text-secondary)] tabular-nums"
												>{i + 2}</span
											>{step}
										</li>
									{/each}
								</ol>
							{/if}
							{#if rules.length}
								<div>
									<p class={label}>Rules it keeps</p>
									<ul class="mt-1 space-y-1 text-sm text-[var(--text-primary)]">
										{#each rules as r (r.id)}
											<li>{r.text} <span class={label}>({r.who})</span></li>
										{/each}
									</ul>
								</div>
							{/if}
							{#if notes.length}
								<div>
									<p class={label}>Notes from the lead</p>
									<ul class="mt-1 space-y-1 text-sm text-[var(--text-primary)]">
										{#each notes as n (n.n)}<li>{n.text}</li>{/each}
									</ul>
								</div>
							{/if}
							{#if left.length}
								<div>
									<p class={label}>Left behind</p>
									<ul class="mt-1 divide-y divide-[var(--border)]">
										{#each left as item, i (i)}
											<li
												class="flex items-center gap-3 py-2 text-sm text-[var(--text-primary)]"
											>
												<span
													class="min-w-0 flex-1 [overflow-wrap:anywhere]"
													>{item.what}</span
												>
												{#if item.remedy}
													<button
														type="button"
														onclick={() => copy(`fix${i}`, item.remedy)}
														class={rowBtn}
														>{copied === `fix${i}`
															? 'Copied'
															: 'Copy fix'}</button
													>
												{/if}
											</li>
										{/each}
									</ul>
								</div>
							{/if}
						{:else if detail.type === 'record'}
							{@render frame('Brief and record', 'bg-[var(--border)]', work.title)}
							{#if work.problems.length}
								<ul class="space-y-1">
									{#each work.problems as problem, i (i)}
										<li
											class="flex items-start gap-1.5 text-[13px] text-[var(--warning)] [overflow-wrap:anywhere]"
										>
											<TriangleAlert
												size={14}
												class="mt-0.5 shrink-0"
												aria-hidden="true"
											/>
											<span>{problem}</span>
										</li>
									{/each}
								</ul>
							{/if}
							<div
								role="tablist"
								aria-label="Record"
								class="flex gap-1 border-b border-[var(--border)]"
							>
								{#each TABS as t (t)}
									<button
										type="button"
										role="tab"
										aria-selected={tab === t}
										onclick={() => (tab = t)}
										class="-mb-px min-h-10 border-b-2 px-2.5 text-sm {tab === t
											? 'border-[var(--text-primary)] font-medium text-[var(--text-primary)]'
											: 'border-transparent text-[var(--text-secondary)] hover:text-[var(--text-primary)]'}"
										>{t}</button
									>
								{/each}
							</div>
							<div role="tabpanel" aria-label={tab} class="space-y-5">
								{#if tab === 'Brief'}
									<WorkBrief {work} now={ctx.now} />
								{:else if tab === 'Sessions'}
									{#if work.read === 'kept' && work.sessions.length}
										<SessionStrip {work} />
									{:else}
										<p class="text-sm text-[var(--text-secondary)]">
											No sessions recorded
										</p>
									{/if}
									<DevLog entries={devLog} now={ctx.now} />
								{:else if tab === 'Repos'}
									<WorkMap
										{work}
										joined={ctx.joined}
										activeRepo={repo}
										compact
										now={ctx.now}
									/>
								{:else}
									{#if work.decisions.length}
										<DecisionList
											decisions={work.decisions}
											all={work.decisions}
											now={ctx.now}
											ticketHref={(key) => {
												const t = work.tickets.find((x) => x.key === key);
												return t
													? repoHref(work, t.repo, key)
													: workHref(work);
											}}
										/>
									{:else}
										<p class="text-sm text-[var(--text-secondary)]">
											No decisions recorded
										</p>
									{/if}
									{#if hands.length}
										<div>
											<p class={label}>
												Where one repo's change forces another's
											</p>
											<StepList
												steps={hands}
												now={ctx.now}
												numbered
												closed={!!work.closed}
											/>
										</div>
									{/if}
								{/if}
							</div>
						{:else}
							{@render frame('Cleared', 'bg-[var(--border)]', 'This has cleared')}
						{/if}
					</div>
				{/if}
			</aside>
		{/if}
	{/if}
</WorkGate>

<style>
	.scrim {
		animation: scrim-in 0.2s ease-out;
	}
	@keyframes scrim-in {
		from {
			opacity: 0;
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.scrim {
			animation: none;
		}
	}
</style>
