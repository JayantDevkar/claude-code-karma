<script lang="ts">
	import type { Work, WorkTicket } from '$lib/api-types';
	import { credit, lastCommit, nextStep, ticketColumn } from '$lib/utils/works-chain';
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

	const column = $derived(ticketColumn(work, ticket));
	const stages = $derived(column === null || column === 'unread' ? null : ticket.stages);
	const commit = $derived(lastCommit(ticket));
	const elsewhere = $derived(!!commit && commit.repo !== ticket.repo);
	// the credit line's own words, so a cut third line can still be read
	const creditText = $derived(
		commit
			? [credit(work, commit).words, elsewhere ? commit.repo : '', ago(commit.at, now)]
					.filter(Boolean)
					.join(' · ')
			: ''
	);
	const next = $derived(nextStep(work, ticket.repo, ticket.key));
	const gone = $derived(
		ticket.branches.length === 0 && ticket.kept_branches.some((b) => b.mark === 'gone')
	);
</script>

<div class="grid min-w-0 gap-1.5">
	<div class="flex min-w-0 items-center gap-1.5 text-xs leading-[18px]">
		<a
			href={repoHref(work, ticket.repo, ticket.key)}
			data-ticket-link={ticket.key}
			data-opener="ticket:{ticket.key}"
			data-sveltekit-noscroll
			class="block min-w-0 truncate hover:underline"
		>
			<span class="font-mono font-semibold text-[var(--text-primary)]">{ticket.key}</span>
			{#if title}
				<span class="text-[var(--text-muted)]">{ticket.title}</span>
			{/if}
		</a>
		{#if gone}
			<span
				class="shrink-0 rounded-full border border-[var(--border-hover)] px-1.5 text-[11px] leading-[18px] whitespace-nowrap text-[var(--text-secondary)]"
				>branch gone</span
			>
		{/if}
	</div>
	<StageRail {stages} size="box" label={ticket.key} />
	{#if commit}
		<div class="grid grid-cols-[62px_minmax(0,1fr)] gap-1.5 text-xs leading-[18px]">
			<span class="text-[var(--text-muted)]">Last done</span>
			<span class="block min-w-0">
				<span class="block truncate text-[var(--text-primary)]" title={commit.subject}
					>{commit.subject}</span
				>
				<span data-credit class="block h-9 overflow-hidden" title={creditText}>
					<CreditLine {work} {commit} {now} showRepo={elsewhere} />
				</span>
			</span>
		</div>
	{/if}
	{#if next}
		<div class="grid grid-cols-[62px_minmax(0,1fr)] gap-1.5 text-xs leading-[18px]">
			<span class="text-[var(--text-muted)]">Next</span>
			<span class="block min-w-0 truncate text-[var(--text-primary)]" title={next.text}
				>{next.text}</span
			>
		</div>
	{/if}
</div>
