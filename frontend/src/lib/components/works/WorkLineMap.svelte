<script module lang="ts">
	import type { FlagLine, SessionActivity, Work, WorkActivity } from '$lib/api-types';
	import { railStops, type RailStop } from '$lib/utils/works-chain';

	/** What a mark on the map opens in the drawer */
	export type MapPick =
		| { type: 'session'; id: string }
		| { type: 'flag'; index: number }
		| { type: 'claim'; id: string };

	export interface Train {
		s: SessionActivity;
		name: string;
		waiting: boolean;
	}

	export interface MapLine {
		key: string;
		repo: string;
		title: string;
		/** Index of the furthest stage reached, -1 for none */
		reached: number;
		stops: RailStop[];
		trains: Train[];
		flags: number[];
	}

	/** "exporter" for eng-100-exporter in ENG-100 */
	export function shortName(work: Work, name: string): string {
		const cut = name.toLowerCase().startsWith(`${work.key.toLowerCase()}-`)
			? name.slice(work.key.length + 1)
			: name;
		return cut || name;
	}

	/** The ticket a session works on: its newest task's ticket, else the only ticket in its repo */
	export function sessionTicket(work: Work, id: string): string {
		const task = [...work.tasks].reverse().find((t) => t.session === id && t.ticket);
		if (task) return task.ticket;
		const repo = work.sessions.find((s) => s.id === id)?.repo;
		const inRepo = repo ? work.tickets.filter((t) => t.repo === repo) : [];
		return inRepo.length === 1 ? inRepo[0].key : '';
	}

	/** The session a flag names, longest name first so eng-100-exporter beats eng-100 */
	export function flagSession(work: Work, text: string): string {
		const lower = text.toLowerCase();
		return (
			work.sessions
				.filter((s) => s.name && lower.includes(s.name.toLowerCase()))
				.sort((a, b) => b.name.length - a.name.length)[0]?.id ?? ''
		);
	}

	/** The ticket a flag is about: a ticket key in its text, else the ticket of a session it names */
	export function flagTicket(work: Work, text: string): string {
		const lower = text.toLowerCase();
		const byKey = work.tickets.find((t) => lower.includes(t.key.toLowerCase()));
		if (byKey) return byKey.key;
		const id = flagSession(work, text);
		return id ? sessionTicket(work, id) : '';
	}

	export function mapLines(
		work: Work,
		activity: WorkActivity | null,
		flags: FlagLine[]
	): { lines: MapLine[]; loose: { trains: Train[]; flags: number[] } } {
		const lines: MapLine[] = work.tickets.map((t) => {
			const stops = railStops(t.stages);
			return {
				key: t.key,
				repo: t.repo,
				title: t.title,
				reached: stops.findIndex((s) => s.furthest),
				stops,
				trains: [],
				flags: []
			};
		});
		const byKey = new Map(lines.map((l) => [l.key, l]));
		const loose = { trains: [] as Train[], flags: [] as number[] };
		for (const s of activity?.sessions ?? []) {
			if (s.status === 'ended') continue;
			const known = work.sessions.find((w) => w.id === s.session_id);
			const train = {
				s,
				name: shortName(work, known?.name || s.session_id.slice(0, 8)),
				waiting: !!s.waiting
			};
			const line = byKey.get(sessionTicket(work, s.session_id));
			(line ? line.trains : loose.trains).push(train);
		}
		flags.forEach((flag, index) => {
			const line = byKey.get(flagTicket(work, flag.text));
			(line ? line.flags : loose.flags).push(index);
		});
		return { lines, loose };
	}
</script>

<script lang="ts">
	import { STAGES, railText } from '$lib/utils/works-chain';
	import { repoHref } from '$lib/utils/works-view';

	interface Props {
		work: Work;
		activity: WorkActivity | null;
		flags: FlagLine[];
		/** The mark whose detail is open, for its ring */
		picked: MapPick | null;
		onpick: (pick: MapPick) => void;
	}

	let { work, activity, flags, picked, onpick }: Props = $props();

	const map = $derived(mapLines(work, activity, flags));

	// Lines at main past the fifth fold into one row, so a big Work keeps the map short
	const SHOWN = 5;
	let unfold = $state(false);
	const moving = $derived(map.lines.filter((l) => l.reached < 3));
	const atMain = $derived(map.lines.filter((l) => l.reached === 3));
	const shown = $derived(
		unfold
			? [...moving, ...atMain]
			: [...moving, ...atMain.slice(0, Math.max(0, SHOWN - moving.length))]
	);
	const folded = $derived(map.lines.length - shown.length);

	const STATION = ['Branch', 'PR', 'Dev', 'Main'];
	/** A stop's place on the track; the last 2.5rem holds the marks of a line at main */
	const at = (i: number) => `calc((100% - 2.5rem) * ${i} / 3)`;

	/** The one thing a line's head says: waiting beats running */
	const head = (l: MapLine) => l.trains.find((t) => t.waiting) ?? l.trains[0] ?? null;

	const ringed = (p: MapPick) =>
		!!picked &&
		((p.type === 'session' && picked.type === 'session' && picked.id === p.id) ||
			(p.type === 'flag' && picked.type === 'flag' && picked.index === p.index));
	const ring = 'ring-2 ring-[var(--text-primary)] ring-offset-2 ring-offset-[var(--bg-subtle)]';
	// Small marks, finger-sized hits
	const hit = "relative after:absolute after:-inset-3 after:content-['']";
</script>

{#snippet dot(t: Train)}
	<button
		type="button"
		onclick={() => onpick({ type: 'session', id: t.s.session_id })}
		aria-label={t.waiting
			? `${t.name} is waiting on you`
			: `${t.name} is running: ${t.s.doing || 'working'}`}
		title={t.waiting ? `${t.name}: waiting on you` : `${t.name}: ${t.s.doing || 'running'}`}
		class="{hit} flex h-3 w-3 shrink-0 items-center justify-center rounded-full {t.waiting
			? 'bg-[var(--error)]'
			: 'bg-[var(--success)]'} {ringed({ type: 'session', id: t.s.session_id }) ? ring : ''}"
	>
		{#if t.waiting}
			<span
				class="absolute inset-0 animate-ping rounded-full bg-[var(--error)] opacity-40 motion-reduce:hidden"
			></span>
		{/if}
	</button>
{/snippet}

{#snippet flagCount(indexes: number[])}
	<button
		type="button"
		onclick={() => onpick({ type: 'flag', index: indexes[0] })}
		aria-label="{indexes.length} {indexes.length === 1
			? 'claim'
			: 'claims'} the record does not back"
		title="Claimed, not in the record"
		class="{hit} text-xs font-semibold text-[var(--error)] tabular-nums {ringed({
			type: 'flag',
			index: indexes[0]
		})
			? ring + ' rounded'
			: ''}">✕{indexes.length > 1 ? indexes.length : ''}</button
	>
{/snippet}

<div class="min-w-0">
	<div
		class="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-x-4 sm:grid-cols-[minmax(9rem,14rem)_minmax(0,1fr)]"
	>
		<!-- Station names once, over the tracks -->
		<div></div>
		<div class="relative h-5" aria-hidden="true">
			{#each STATION as name, i (name)}
				<span
					class="absolute top-0 text-xs text-[var(--text-secondary)] {i === 0
						? ''
						: '-translate-x-1/2'}"
					style="left: {at(i)}">{name}</span
				>
			{/each}
		</div>

		{#each shown as l (l.key)}
			{@const t = head(l)}
			<a
				href={repoHref(work, l.repo, l.key)}
				data-opener="line:{l.key}"
				data-sveltekit-noscroll
				class="flex h-10 min-w-0 items-center gap-2 text-sm text-[var(--text-primary)] hover:underline"
				title={l.title}
			>
				<span class="shrink-0 font-mono text-xs">{l.key}</span>
				<span class="truncate max-sm:hidden">{l.title || l.repo}</span>
			</a>
			<div class="relative h-10" role="group" aria-label="{l.key}: {railText(l.stops)}">
				<!-- how far the ticket got, in one ink; grey only for the road still ahead -->
				{#if l.reached < 3}
					<span
						class="absolute top-1/2 h-0.5 -translate-y-1/2 bg-[var(--border)]"
						style="left: {at(Math.max(l.reached, 0))}; width: calc({at(3)} - {at(
							Math.max(l.reached, 0)
						)})"
					></span>
				{/if}
				{#if l.reached > 0}
					<span
						class="absolute top-1/2 left-0 h-0.5 -translate-y-1/2 bg-[var(--text-primary)]"
						style="width: {at(l.reached)}"
					></span>
				{/if}
				{#each STAGES as stage, i (stage)}
					{#if i <= l.reached}
						<span
							class="absolute top-1/2 h-1.5 w-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-[var(--text-primary)]"
							style="left: {at(i)}"
						></span>
					{/if}
				{/each}
				<!-- what is wrong, or moving, sits just past the head -->
				{#if t || l.flags.length}
					<span
						class="absolute top-1/2 flex -translate-y-1/2 items-center gap-3"
						style="left: calc({at(Math.max(l.reached, 0))} + 0.75rem)"
					>
						{#if t}{@render dot(t)}{/if}
						{#if l.flags.length}{@render flagCount(l.flags)}{/if}
					</span>
				{/if}
			</div>
		{/each}
	</div>

	{#if folded > 0 || unfold}
		<button
			type="button"
			onclick={() => (unfold = !unfold)}
			class="mt-1 min-h-10 text-[13px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
			>{unfold
				? 'Fold the lines at main'
				: `${folded} more ${folded === 1 ? 'line' : 'lines'} at main`}</button
		>
	{/if}

	{#if map.loose.trains.length || map.loose.flags.length}
		<p
			class="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-[var(--text-secondary)]"
		>
			No ticket known for
			{#each map.loose.trains as t (t.s.session_id)}
				<span class="inline-flex items-center gap-1.5">{@render dot(t)}{t.name}</span>
			{/each}
			{#if map.loose.flags.length}{@render flagCount(map.loose.flags)}{/if}
		</p>
	{/if}
</div>
