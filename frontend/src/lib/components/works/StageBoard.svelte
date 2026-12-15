<script module lang="ts">
	import type { Work, WorkTicket } from '$lib/api-types';

	export interface BoardRow {
		id: string;
		work: Work;
		tickets: WorkTicket[];
		/** The row header, for assistive technology; the `head` snippet is what shows */
		name: string;
		dimmed?: boolean;
		/** Where a cell's "+N" goes; the Work when absent */
		more?: string;
	}

	export const CHIPS_PER_CELL = 4;

	/** The classes that make the stack a table from a container width, written out whole for Tailwind */
	const TABLE_AT = {
		600: {
			head: 'sr-only @min-[600px]:not-sr-only @min-[600px]:grid @min-[600px]:grid-cols-[minmax(6rem,8rem)_repeat(var(--cols),minmax(0,1fr))] @min-[600px]:border-b',
			corner: '@min-[600px]:col-start-1',
			row: '@min-[600px]:grid @min-[600px]:grid-cols-[minmax(6rem,8rem)_repeat(var(--cols),minmax(0,1fr))]',
			name: '@min-[600px]:col-start-1 @min-[600px]:bg-[var(--bg-subtle)]',
			cell: '@min-[600px]:border-l @min-[600px]:border-[var(--border)] @min-[600px]:px-1.5 @min-[600px]:py-3',
			empty: 'hidden @min-[600px]:block',
			label: '@min-[600px]:hidden',
			chips: 'flex flex-wrap gap-1.5 @min-[600px]:flex-col @min-[600px]:flex-nowrap',
			chip: '@min-[600px]:px-1.5'
		},
		720: {
			head: 'sr-only @min-[720px]:not-sr-only @min-[720px]:grid @min-[720px]:grid-cols-[minmax(9rem,14rem)_repeat(var(--cols),minmax(0,1fr))] @min-[720px]:border-b',
			corner: '@min-[720px]:col-start-1',
			row: '@min-[720px]:grid @min-[720px]:grid-cols-[minmax(9rem,14rem)_repeat(var(--cols),minmax(0,1fr))]',
			name: '@min-[720px]:col-start-1 @min-[720px]:bg-[var(--bg-subtle)]',
			cell: '@min-[720px]:border-l @min-[720px]:border-[var(--border)] @min-[720px]:py-3',
			empty: 'hidden @min-[720px]:block',
			label: '@min-[720px]:hidden',
			chips: 'flex flex-col gap-1.5',
			chip: ''
		}
	};
</script>

<script lang="ts">
	import type { Snippet } from 'svelte';
	import {
		COLUMN_LABEL,
		STAGES,
		lastCommit,
		notStartedWord,
		ticketColumn,
		type Column
	} from '$lib/utils/works-chain';
	import { ago, repoHref, workHref } from '$lib/utils/works-view';
	import TicketCloud from './TicketCloud.svelte';
	import { goto } from '$app/navigation';

	interface Props {
		rows: BoardRow[];
		head: Snippet<[BoardRow]>;
		/** What a chip says besides its key: its repo and age, its title, or nothing */
		chip: 'repo' | 'title' | 'key';
		now: number;
		/** Names the table for assistive technology */
		caption: string;
	}

	let { rows, head, chip, now, caption }: Props = $props();

	const ORDER: Column[] = ['none', ...STAGES, 'unread'];

	const moreName = (n: number, col: Column) =>
		`${n} more ticket${n === 1 ? '' : 's'}, ${COLUMN_LABEL[col]}`;

	const placed = $derived(
		rows.map((row) => {
			const cells = new Map<Column, WorkTicket[]>();
			for (const ticket of row.tickets) {
				const col = ticketColumn(row.work, ticket);
				if (col) cells.set(col, [...(cells.get(col) ?? []), ticket]);
			}
			return { row, cells };
		})
	);

	const columns = $derived.by(() => {
		const used = new Set(placed.flatMap((p) => [...p.cells.keys()]));
		return ORDER.filter((col) => used.has(col) || (col !== 'none' && col !== 'unread'));
	});

	// A plain click opens the ticket's recap in place; a modified click still follows the link
	let cloud = $state<{ work: Work; ticket: WorkTicket; el: HTMLElement } | null>(null);
	function openCloud(e: MouseEvent, work: Work, ticket: WorkTicket) {
		if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
		e.preventDefault();
		const el = e.currentTarget as HTMLElement;
		cloud = cloud?.ticket === ticket ? null : { work, ticket, el };
	}

	// key chips are narrow, so five columns of them fit from 600 px
	const at = $derived(TABLE_AT[chip === 'key' ? 600 : 720]);
	// a key chip's key never breaks inside itself
	const keyWrap = $derived(chip === 'key' ? 'whitespace-nowrap' : '[overflow-wrap:anywhere]');
</script>

{#snippet chipLink(row: BoardRow, ticket: WorkTicket, col: Column)}
	{@const commit = lastCommit(ticket)}
	{@const when = commit ? ago(commit.at, now) : ''}
	{@const word = col === 'none' ? notStartedWord(ticket) : ''}
	{@const also = (chip === 'repo' ? [ticket.repo, word, when] : [word]).filter(Boolean)}
	<a
		href={repoHref(row.work, ticket.repo, ticket.key)}
		data-chip={ticket.key}
		data-opener="chip:{ticket.key}"
		aria-haspopup="dialog"
		aria-expanded={cloud?.ticket === ticket}
		onclick={(e) => openCloud(e, row.work, ticket)}
		ondblclick={(e) => {
			cloud = null;
			void goto((e.currentTarget as HTMLAnchorElement).href);
		}}
		aria-label={[ticket.key, ticket.title, ...also, COLUMN_LABEL[col]]
			.filter(Boolean)
			.join(', ')}
		class="block min-h-11 min-w-0 rounded-[10px] border border-[var(--border-hover)] bg-[var(--bg-base)] px-2 py-1 hover:border-[var(--text-faint)] hover:bg-[var(--bg-subtle)] {at.chip}"
	>
		{#if chip === 'title'}
			<span
				class="block truncate text-xs"
				title={[ticket.key, ticket.title].filter(Boolean).join(' ')}
			>
				<span class="font-mono font-semibold text-[var(--text-primary)]">{ticket.key}</span>
				<span class="text-[var(--text-secondary)]">{ticket.title}</span>
			</span>
			{#if word}
				<span class="block text-[11px] leading-4 text-[var(--text-secondary)]">{word}</span>
			{/if}
		{:else}
			<span class="block font-mono text-xs font-semibold text-[var(--text-primary)] {keyWrap}"
				>{ticket.key}</span
			>
			{#if also.length}
				<span
					class="block text-[11px] leading-4 text-[var(--text-secondary)] [overflow-wrap:anywhere]"
					>{also.join(', ')}</span
				>
			{/if}
		{/if}
	</a>
{/snippet}

<div class="@container">
	<!-- svelte-ignore a11y_no_redundant_roles (set so the table survives the display change) -->
	<table
		role="table"
		aria-colcount={columns.length + 2}
		style:--cols={columns.length}
		class="block w-full overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--bg-base)] text-left"
	>
		<caption class="sr-only">{caption}</caption>
		<!-- svelte-ignore a11y_no_redundant_roles (set so the table survives the display change) -->
		<thead role="rowgroup" class="block">
			<!-- svelte-ignore a11y_no_redundant_roles (set so the table survives the display change) -->
			<tr role="row" class="{at.head} border-[var(--border)] bg-[var(--bg-muted)]">
				<th role="columnheader" scope="col" aria-colindex="1" class="sr-only">Name</th>
				<td role="cell" aria-colindex="2" class="block {at.corner}"></td>
				{#each columns as col, i (col)}
					<th
						role="columnheader"
						scope="col"
						aria-colindex={i + 3}
						style:grid-column={i + 2}
						class="border-l border-[var(--border)] px-3 py-2 text-left text-xs font-semibold text-[var(--text-secondary)]"
					>
						{COLUMN_LABEL[col]}
					</th>
				{/each}
			</tr>
		</thead>
		<!-- svelte-ignore a11y_no_redundant_roles (set so the table survives the display change) -->
		<tbody role="rowgroup" class="block">
			{#each placed as { row, cells } (row.id)}
				<!-- svelte-ignore a11y_no_redundant_roles (set so the table survives the display change) -->
				<tr
					role="row"
					data-row={row.id}
					class="block border-b border-[var(--border)] last:border-b-0 {at.row}"
					class:opacity-70={row.dimmed}
				>
					<th role="rowheader" scope="row" aria-colindex="1" class="sr-only"
						>{row.name}</th
					>
					<td role="cell" aria-colindex="2" class="block min-w-0 p-3 {at.name}">
						{@render head(row)}
					</td>
					{#if row.work.read === 'none'}
						<td
							role="cell"
							aria-colindex="3"
							colspan={columns.length}
							aria-colspan={columns.length}
							style:grid-column="2 / -1"
							class="block px-3 pb-3 text-xs text-[var(--text-secondary)] {at.cell}"
						>
							Stages not read
						</td>
					{:else}
						{#each columns as col, i (col)}
							{@const tickets = cells.get(col) ?? []}
							{@const more = tickets.length - CHIPS_PER_CELL}
							<td
								role="cell"
								aria-colindex={i + 3}
								data-col={col}
								style:grid-column={i + 2}
								class="min-w-0 px-3 pb-3 {at.cell} {tickets.length
									? 'block'
									: at.empty}"
							>
								{#if tickets.length}
									<span
										data-col-label
										aria-hidden="true"
										class="mb-1 block text-[11px] font-semibold text-[var(--text-secondary)] {at.label}"
										>{COLUMN_LABEL[col]}</span
									>
									<div class={at.chips}>
										{#each tickets.slice(0, CHIPS_PER_CELL) as ticket, n (n)}
											{@render chipLink(row, ticket, col)}
										{/each}
										{#if more > 0}
											<a
												href={row.more ?? workHref(row.work)}
												aria-label={moreName(more, col)}
												class="inline-flex min-h-11 min-w-6 items-center self-start px-1 text-xs font-medium text-[var(--text-secondary)] underline underline-offset-2 hover:text-[var(--text-primary)]"
												>+{more}</a
											>
										{/if}
									</div>
								{/if}
							</td>
						{/each}
					{/if}
				</tr>
			{/each}
		</tbody>
	</table>
</div>

{#if cloud}
	<TicketCloud
		work={cloud.work}
		ticket={cloud.ticket}
		{now}
		anchor={cloud.el}
		onclose={() => (cloud = null)}
	/>
{/if}
