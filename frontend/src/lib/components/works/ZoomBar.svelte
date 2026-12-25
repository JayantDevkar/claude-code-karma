<script lang="ts">
	import { layerOf } from '$lib/utils/works-view';

	interface Props {
		workKey?: string;
		repo?: string;
		ticket?: string;
	}

	let { workKey, repo, ticket }: Props = $props();

	interface Layer {
		n: number;
		label: string;
		/** What was chosen at this layer, or a stand-in for what is still to choose */
		name: string;
		chosen: boolean;
		href: string;
	}

	const current = $derived(layerOf({ key: workKey, repo, ticket }));

	const layers = $derived.by((): Layer[] => {
		const work = workKey ? `/works/${encodeURIComponent(workKey)}` : '';
		const inRepo = repo ? `${work}/${encodeURIComponent(repo)}` : '';
		const onTicket = ticket ? `${inRepo}/${encodeURIComponent(ticket)}` : '';
		return [
			{ n: 1, label: 'All work', name: '', chosen: true, href: '/works' },
			{ n: 2, label: 'Work', name: workKey || 'a Work', chosen: !!workKey, href: work },
			{ n: 3, label: 'Repo', name: repo || 'a repo', chosen: !!repo, href: inRepo },
			{ n: 4, label: 'Ticket', name: ticket || 'a ticket', chosen: !!ticket, href: onTicket },
			{ n: 5, label: 'Session', name: 'its session', chosen: false, href: '' }
		];
	});
</script>

{#snippet cell(layer: Layer)}
	<span class="block whitespace-nowrap text-xs font-semibold">{layer.n} · {layer.label}</span>
	{#if layer.name}
		<span
			class="block max-w-[16rem] truncate text-xs {layer.chosen
				? 'text-[var(--text-primary)]'
				: 'text-[var(--text-secondary)]'}"
			title={layer.chosen ? layer.name : undefined}>{layer.name}</span
		>
	{/if}
{/snippet}

<nav
	aria-label="Zoom"
	class="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)]"
>
	<ol class="flex w-max min-w-full items-start">
		{#each layers as layer (layer.n)}
			<li class="flex-none border-[var(--border)] {layer.n > 1 ? 'border-l' : ''}">
				{#if layer.n < current}
					<a
						href={layer.href}
						data-sveltekit-noscroll={layer.n >= 2 ? '' : undefined}
						class="block px-3 py-2 text-[var(--accent)] hover:bg-[var(--bg-muted)] focus-visible:[box-shadow:inset_0_0_0_2px_var(--accent)]!"
					>
						{@render cell(layer)}
					</a>
				{:else if layer.n === current}
					<span
						aria-current="page"
						class="block bg-[var(--accent-subtle)] px-3 py-2 text-[var(--text-primary)]"
					>
						{@render cell(layer)}
					</span>
				{:else}
					<span class="block px-3 py-2 text-[var(--text-secondary)]">
						{@render cell(layer)}
					</span>
				{/if}
			</li>
		{/each}
	</ol>
</nav>
