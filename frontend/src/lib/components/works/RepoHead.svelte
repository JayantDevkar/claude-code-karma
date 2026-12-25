<script lang="ts">
	import type { Work } from '$lib/api-types';
	import { repoWorkers } from '$lib/utils/works-chain';
	import { needItems, repoHref, repoState } from '$lib/utils/works-view';
	import StateChip from './StateChip.svelte';

	interface Props {
		work: Work;
		repo: string;
		/** local-agent joined the record; without it the agents were not read */
		joined: boolean;
		/** The repo's panel is open */
		active?: boolean;
		/** The one-repo map's heading, in place of a box's head */
		heading?: boolean;
	}

	let { work, repo, joined, active = false, heading = false }: Props = $props();

	/** How many of who works here are named */
	const NAMED = 2;

	const needs = $derived(needItems(work, { repo }).length);
	const status = $derived(repoState(work, repo));
	const workers = $derived(repoWorkers(work, repo));
	const names = $derived(workers.slice(0, NAMED).map((w) => w.who || w.id.slice(0, 8)));
	const others = $derived(Math.max(0, workers.length - NAMED));
	const agent = $derived(workers.some((w) => w.agent));
</script>

{#snippet name()}
	<a
		href={repoHref(work, repo)}
		data-repo={repo}
		data-opener="repo:{repo}"
		data-sveltekit-noscroll
		aria-current={active ? 'true' : undefined}
		class={heading
			? 'block min-w-0 truncate text-base font-semibold text-[var(--text-primary)] hover:underline'
			: '-my-3 min-w-0 truncate py-3 text-sm font-semibold text-[var(--text-primary)] hover:underline'}
		title={repo}>{repo}</a
	>
{/snippet}

<div
	class={heading
		? 'flex min-w-0 items-center gap-2'
		: 'flex h-5 min-w-0 items-center justify-between gap-2'}
>
	{#if heading}
		<h3 class="min-w-0">{@render name()}</h3>
	{:else}
		{@render name()}
	{/if}
	{#if needs}
		<span
			aria-hidden="true"
			class="inline-flex h-5 min-w-5 shrink-0 items-center justify-center rounded-full bg-[var(--accent)] px-1.5 text-xs font-bold text-[var(--bg-base)]"
			>{needs}</span
		>
		<span class="sr-only">{needs === 1 ? '1 thing needs you' : `${needs} things need you`}</span
		>
	{/if}
</div>
<div
	data-workers
	class={heading
		? 'flex min-h-[22px] min-w-0 items-center gap-1 text-xs leading-4 text-[var(--text-secondary)]'
		: 'flex h-[22px] min-w-0 items-center gap-1 text-[11px] leading-4 text-[var(--text-secondary)]'}
>
	{#if names.length}
		<span data-workers-names class="min-w-0 truncate" title={names.join(', ')}
			>{names.join(', ')}</span
		>
		{#if others}
			<span data-workers-more aria-hidden="true" class="shrink-0 text-[var(--text-secondary)]"
				>+{others}</span
			>
			<span class="sr-only"
				>{others === 1 ? '1 more session' : `${others} more sessions`}</span
			>
		{/if}
	{:else}
		<span class="text-[var(--text-secondary)]">{joined ? 'No agent' : 'Agents not read'}</span>
	{/if}
	{#if agent}
		<span class={heading ? 'flex shrink-0' : 'ml-auto flex shrink-0'}
			><StateChip tone={status.tone} label={status.label} /></span
		>
	{/if}
</div>
