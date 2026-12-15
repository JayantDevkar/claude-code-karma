<script lang="ts">
	import type { Work, WorkTicket } from '$lib/api-types';
	import { credit, foundWords, ticketParts } from '$lib/utils/works-chain';
	import { ago, repoHref } from '$lib/utils/works-view';
	import CreditLine from './CreditLine.svelte';
	import StageRail from './StageRail.svelte';

	interface Props {
		work: Work;
		ticket: WorkTicket;
		now: number;
		/** Off where the box already names the ticket */
		title?: boolean;
	}

	let { work, ticket, now, title = true }: Props = $props();

	const parts = $derived(ticketParts(work, ticket));
	const commit = $derived(parts.last);
	const elsewhere = $derived(!!commit && commit.repo !== ticket.repo);
	const found = $derived(commit ? foundWords(commit) : '');
	// the credit area's full text, for when its two lines cut it
	const creditText = $derived(
		commit
			? [credit(work, commit).words, elsewhere ? commit.repo : '', ago(commit.at, now), found]
					.filter(Boolean)
					.join(', ')
			: ''
	);
	const next = $derived(parts.next);
</script>

<div class="grid min-w-0 gap-1.5">
	<div class="flex min-w-0 items-center gap-1.5 text-xs leading-[18px]">
		<a
			href={repoHref(work, ticket.repo, ticket.key)}
			data-ticket-link={ticket.key}
			data-opener="ticket:{ticket.key}"
			data-sveltekit-noscroll
			title={[ticket.key, ticket.title].filter(Boolean).join(' ')}
			class="-my-3 block min-w-0 truncate py-3 hover:underline"
		>
			<span class="font-mono font-semibold text-[var(--text-primary)]">{ticket.key}</span>
			{#if title}
				<span class="text-[var(--text-secondary)]">{ticket.title}</span>
			{/if}
		</a>
		{#if parts.gone}
			<span
				class="shrink-0 rounded-full border border-[var(--border-hover)] px-1.5 text-[11px] leading-[18px] whitespace-nowrap text-[var(--text-secondary)]"
				>branch gone</span
			>
		{/if}
	</div>
	<StageRail stages={parts.rail ? ticket.stages : null} size="box" label={ticket.key} />
	{#if commit}
		<div class="grid grid-cols-[62px_minmax(0,1fr)] gap-1.5 text-xs leading-[18px]">
			<span class="text-[var(--text-secondary)]">Last done</span>
			<span class="block min-w-0">
				<span class="block truncate text-[var(--text-primary)]" title={commit.subject}
					>{commit.subject}</span
				>
				<span data-credit class="block h-9 overflow-hidden" title={creditText}>
					<CreditLine {work} {commit} {now} showRepo={elsewhere} {found} />
				</span>
			</span>
		</div>
	{/if}
	{#if next}
		<div class="grid grid-cols-[62px_minmax(0,1fr)] gap-1.5 text-xs leading-[18px]">
			<span class="text-[var(--text-secondary)]">Next</span>
			<span class="block min-w-0 truncate text-[var(--text-primary)]" title={next.text}
				>{next.text}</span
			>
		</div>
	{/if}
</div>
