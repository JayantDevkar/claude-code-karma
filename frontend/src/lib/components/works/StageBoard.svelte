<script module lang="ts">
	import type { Work, WorkTicket } from '$lib/api-types';

	export interface BoardRow {
		id: string;
		work: Work;
		tickets: WorkTicket[];
		/** The row header, for assistive technology; the `head` snippet is what shows */
		name: string;
		dimmed?: boolean;
	}

	export const CHIPS_PER_CELL = 4;

	const ROW_GRID =
		'@min-[720px]:grid-cols-[minmax(9rem,14rem)_repeat(var(--cols),minmax(0,1fr))]';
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
		aria-label={[ticket.key, ticket.title, ...also, COLUMN_LABEL[col]]
			.filter(Boolean)
			.join(', ')}
		class="block min-h-11 min-w-0 rounded-[10px] border border-[var(--border-hover)] bg-[var(--bg-base)] px-2 py-1 hover:border-[var(--text-faint)] hover:bg-[var(--bg-subtle)]"
	>
		{#if chip === 'title'}
			<span class="block truncate text-xs">
				<span class="font-mono font-semibold text-[var(--text-primary)]">{ticket.key}</span>
				<span class="text-[var(--text-muted)]">{ticket.title}</span>
			</span>
			{#if word}
				<span class="block text-[11px] leading-4 text-[var(--text-muted)]">{word}</span>
			{/if}
		{:else}
			<span
				class="block font-mono text-xs font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]"
				>{ticket.key}</span
			>
			{#if also.length}
				<span
					class="block text-[11px] leading-4 text-[var(--text-muted)] [overflow-wrap:anywhere]"
					>{also.join(' · ')}</span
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
			<tr
				role="row"
				class="sr-only @min-[720px]:not-sr-only @min-[720px]:grid {ROW_GRID} border-[var(--border)] bg-[var(--bg-muted)] @min-[720px]:border-b"
			>
				<th role="columnheader" scope="col" aria-colindex="1" class="sr-only">Name</th>
				<td role="cell" aria-colindex="2" class="block @min-[720px]:col-start-1"></td>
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
					class="block border-b border-[var(--border)] last:border-b-0 @min-[720px]:grid {ROW_GRID}"
					class:opacity-70={row.dimmed}
				>
					<th role="rowheader" scope="row" aria-colindex="1" class="sr-only"
						>{row.name}</th
					>
					<td
						role="cell"
						aria-colindex="2"
						class="block min-w-0 p-3 @min-[720px]:col-start-1 @min-[720px]:bg-[var(--bg-subtle)]"
					>
						{@render head(row)}
					</td>
					{#if row.work.read === 'none'}
						<td
							role="cell"
							aria-colindex="3"
							colspan={columns.length}
							aria-colspan={columns.length}
							style:grid-column="2 / -1"
							class="block px-3 pb-3 text-xs text-[var(--text-muted)] @min-[720px]:border-l @min-[720px]:border-[var(--border)] @min-[720px]:py-3"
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
								class="min-w-0 px-3 pb-3 @min-[720px]:border-l @min-[720px]:border-[var(--border)] @min-[720px]:py-3 {tickets.length
									? 'block'
									: 'hidden @min-[720px]:block'}"
							>
								{#if tickets.length}
									<span
										data-col-label
										aria-hidden="true"
										class="mb-1 block text-[11px] font-semibold text-[var(--text-muted)] @min-[720px]:hidden"
										>{COLUMN_LABEL[col]}</span
									>
									<div class="flex flex-col gap-1.5">
										{#each tickets.slice(0, CHIPS_PER_CELL) as ticket, n (n)}
											{@render chipLink(row, ticket, col)}
										{/each}
										{#if more > 0}
											<a
												href={workHref(row.work)}
												aria-label={moreName(more, col)}
												class="inline-flex min-h-11 items-center self-start px-1 text-xs font-medium text-[var(--text-secondary)] underline underline-offset-2 hover:text-[var(--text-primary)]"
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
