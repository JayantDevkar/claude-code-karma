import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render } from '@testing-library/svelte';
import type { Work, WorkTicket } from '$lib/api-types';
import { CHIPS_PER_CELL, type BoardRow } from '$lib/components/works/StageBoard.svelte';
import { COLUMN_LABEL, type Column } from '$lib/utils/works-chain';
import { workHref, workRepos } from '$lib/utils/works-view';
import Harness from './fixtures/StageBoardHarness.svelte';
import { KEPT, NOT_READ, OLDER, ONE_REPO, manyTickets } from './fixtures/works-chain';

afterEach(cleanup);

const NOW = Date.parse('2026-12-06T14:00:00Z');

const byRepo = (work: Work): BoardRow[] =>
	workRepos(work).map((repo) => ({
		id: repo,
		work,
		tickets: work.tickets.filter((t) => t.repo === repo),
		name: repo
	}));

const byWork = (...works: Work[]): BoardRow[] =>
	works.map((work) => ({
		id: work.key,
		work,
		tickets: work.tickets,
		name: `${work.key} ${work.title}`
	}));

const board = (rows: BoardRow[], chip: 'repo' | 'title' | 'key' = 'repo') =>
	render(Harness, { props: { rows, chip, now: NOW } });

const ticketOf = (work: Work, key: string): WorkTicket => {
	const found = work.tickets.find((t) => t.key === key);
	if (!found) throw new Error(`no ticket ${key}`);
	return found;
};

const bare = (over: Partial<WorkTicket> & Pick<WorkTicket, 'key' | 'repo'>): WorkTicket => ({
	...ticketOf(KEPT, 'ENG-103'),
	title: `Plan ${over.key}`,
	reached: '',
	stages: [],
	kept_branches: [],
	commits: [],
	commit_count: 0,
	branches: [],
	...over
});

const withTickets = (work: Work, tickets: WorkTicket[]): Work => ({
	...work,
	tickets: [...work.tickets, ...tickets]
});

const text = (el: Element | null | undefined) => el?.textContent?.replace(/\s+/g, ' ').trim() ?? '';

type View = ReturnType<typeof board>;

/** The stage headers, without the leading "Name" that stands over the row header */
const headers = (view: View) =>
	view
		.getAllByRole('columnheader')
		.slice(1)
		.map((h) => text(h));

/** The header over the cell a chip sits in, found by column index */
const columnOf = (view: View, key: string) => {
	const cell = view.container.querySelector(`[data-chip="${key}"]`)?.closest('[role="cell"]');
	if (!cell) throw new Error(`no chip ${key}`);
	const index = cell.getAttribute('aria-colindex');
	const header = view
		.getAllByRole('columnheader')
		.find((h) => h.getAttribute('aria-colindex') === index);
	return text(header);
};

const chips = (view: View) =>
	[...view.container.querySelectorAll('[data-chip]')].map((c) => c.getAttribute('data-chip'));

describe('StageBoard', () => {
	it('a chip per ticket in its column, under the stage names', () => {
		const view = board(byRepo(KEPT));
		expect(headers(view)).toEqual(['branch', 'PR', 'on dev', 'on main']);
		expect(chips(view).sort()).toEqual(['ENG-101', 'ENG-102', 'ENG-103', 'ENG-104']);
		expect(columnOf(view, 'ENG-101')).toBe('on main');
		expect(columnOf(view, 'ENG-102')).toBe('PR');
		expect(columnOf(view, 'ENG-103')).toBe('on dev');
		expect(columnOf(view, 'ENG-104')).toBe('branch');
		const row = (id: string) => view.container.querySelector(`[data-row="${id}"]`);
		expect(row('collector')?.querySelector('[data-chip]')?.getAttribute('data-chip')).toBe(
			'ENG-101'
		);
		expect(row('infra')?.querySelector('[data-chip]')).toBeNull();
		expect(
			view.getByRole('link', {
				name: 'ENG-102, Read rollups, write export file, exporter, 3 h ago, PR'
			})
		).toBeTruthy();
		expect(
			view.getByRole('link', {
				name: 'ENG-101, Emit hourly rollups, collector, 2 d ago, on main'
			})
		).toBeTruthy();
	});

	it('"not started" appears only when a ticket needs it and says which kind', () => {
		const plain = board(byRepo(KEPT));
		expect(headers(plain)).not.toContain('not started');
		expect(plain.container.textContent).not.toContain('not started');
		expect(plain.container.textContent).not.toContain('no branch');
		cleanup();

		const withBranch = ticketOf(KEPT, 'ENG-103').branches;
		const work = withTickets(KEPT, [
			bare({ key: 'ENG-106', repo: 'infra' }),
			bare({ key: 'ENG-107', repo: 'infra', branches: withBranch })
		]);
		const view = board(byRepo(work));
		expect(headers(view)).toEqual(['not started', 'branch', 'PR', 'on dev', 'on main']);
		expect(columnOf(view, 'ENG-106')).toBe('not started');
		expect(columnOf(view, 'ENG-107')).toBe('not started');
		const chip = (key: string) => view.container.querySelector(`[data-chip="${key}"]`);
		expect(text(chip('ENG-106'))).toContain('no branch');
		expect(text(chip('ENG-107'))).toContain('branch, no commits');
		expect(text(chip('ENG-107'))).not.toMatch(/no branch$/);
		expect(text(chip('ENG-102'))).not.toMatch(/no branch|branch, no commits/);
	});

	it('"not read" appears only for an unread ticket', () => {
		const plain = board(byRepo(KEPT));
		expect(headers(plain)).not.toContain('not read');
		expect(plain.container.textContent).not.toContain('not read');
		cleanup();

		const view = board(byRepo(OLDER));
		expect(headers(view)).toEqual(['branch', 'PR', 'on dev', 'on main', 'not read']);
		expect(columnOf(view, 'ENG-123')).toBe('not read');
		expect(columnOf(view, 'ENG-122')).toBe('on dev');
		expect(
			view.getByRole('link', { name: 'ENG-123, Email the report, exporter, not read' })
		).toBeTruthy();
	});

	it('six chips in a cell show four and "+2" with a name that says the stage', () => {
		const work = manyTickets(ONE_REPO, 'scheduler', 8);
		const view = board(byRepo(work));
		const main = view.container.querySelector('[data-col="main"]');
		expect(CHIPS_PER_CELL).toBe(4);
		expect(main?.querySelectorAll('[data-chip]')).toHaveLength(4);
		const more = view.getByRole('link', { name: '2 more tickets, on main' });
		expect(text(more)).toBe('+2');
		expect(more.getAttribute('href')).toBe(workHref(work));
		expect(main?.contains(more)).toBe(true);
		expect(view.getAllByRole('link', { name: /more ticket/ })).toHaveLength(1);
		cleanup();

		const exact = board(byRepo(manyTickets(ONE_REPO, 'scheduler', 6)));
		expect(exact.container.querySelectorAll('[data-col="main"] [data-chip]')).toHaveLength(4);
		expect(exact.queryByRole('link', { name: /more ticket/ })).toBeNull();
		cleanup();

		const one = board(byRepo(manyTickets(ONE_REPO, 'scheduler', 7)));
		expect(text(one.getByRole('link', { name: '1 more ticket, on main' }))).toBe('+1');
	});

	it('"+N" goes where its row says, else to the Work, and is at least 24 px wide', () => {
		const work = manyTickets(ONE_REPO, 'scheduler', 8);
		const view = board(byRepo(work).map((row) => ({ ...row, more: `/panel/${row.id}` })));
		const more = view.getByRole('link', { name: '2 more tickets, on main' });
		expect(more.getAttribute('href')).toBe('/panel/scheduler');
		expect(more.className).toContain('min-w-6');
		cleanup();
		const plain = board(byRepo(work));
		const fallback = plain.getByRole('link', { name: '2 more tickets, on main' });
		expect(fallback.getAttribute('href')).toBe(workHref(work));
		expect(fallback.className).toContain('min-w-6');
	});

	it('a title chip carries its key and title in full where the title is cut', () => {
		const view = board(byRepo(KEPT), 'title');
		const cut = view.container.querySelector('[data-chip="ENG-102"] .truncate');
		expect(cut?.getAttribute('title')).toBe('ENG-102 Read rollups, write export file');
	});

	it('a Work that was not read says "Stages not read" and has no chips and no "not started"', () => {
		const view = board(byWork(NOT_READ));
		expect(chips(view)).toEqual([]);
		expect(headers(view)).toEqual(['branch', 'PR', 'on dev', 'on main']);
		expect(view.container.textContent).not.toContain('not started');
		expect(view.container.textContent).not.toContain('no branch');
		const note = view.getByText('Stages not read');
		const cell = note.closest('[role="cell"]');
		expect(cell?.getAttribute('colspan')).toBe('4');
		expect(cell?.getAttribute('aria-colspan')).toBe('4');
		expect(cell?.getAttribute('aria-colindex')).toBe('3');
		expect(view.getByRole('table').getAttribute('aria-colcount')).toBe('6');
		const row = cell?.parentElement;
		expect(row?.querySelectorAll(':scope > [role="cell"]')).toHaveLength(2);
		expect(row?.querySelector('[data-head]')).toBeTruthy();
	});

	it('chip links are encoded, and no chip is inside another link', () => {
		const odd = { ...ticketOf(ONE_REPO, 'ENG-141'), key: 'ENG/1', repo: 'a b' };
		const work: Work = { ...ONE_REPO, tickets: [odd] };
		const view = board(byRepo(work));
		const chip = view.container.querySelector('[data-chip="ENG/1"]');
		expect(chip?.getAttribute('href')).toBe('/works/ENG-140/a%20b/ENG%2F1');
		expect(chip?.parentElement?.closest('a')).toBeNull();
		expect(chip?.querySelector('a')).toBeNull();
		cleanup();

		const many = board(byRepo(manyTickets(ONE_REPO, 'scheduler', 8)));
		for (const a of many.container.querySelectorAll('[data-chip], a[href]:not([data-head])')) {
			expect(a.parentElement?.closest('a')).toBeNull();
			expect(a.querySelector('a')).toBeNull();
		}
	});

	it("the row header is the row's name alone", () => {
		const view = board(byWork(KEPT, ONE_REPO));
		const heads = view.getAllByRole('rowheader');
		expect(heads.map((h) => h.textContent)).toEqual([
			'ENG-100 Hourly counts export',
			'ENG-140 Scheduler clean-up'
		]);
		expect(view.getByRole('rowheader', { name: 'ENG-100 Hourly counts export' })).toBeTruthy();
		const row = heads[0].closest('[role="row"]');
		const head = row?.querySelector('[data-head="ENG-100"]');
		expect(head?.closest('[role="cell"]')?.parentElement).toBe(row);
		expect(heads[0].contains(head ?? null)).toBe(false);
	});

	it('the three chip kinds: repo with age, title, key only', () => {
		const rows = byRepo(KEPT);
		const repo = board(rows, 'repo');
		const repoChip = repo.container.querySelector('[data-chip="ENG-102"]');
		expect(text(repoChip)).toBe('ENG-102 exporter · 3 h ago');
		cleanup();

		const title = board(rows, 'title');
		const titleChip = title.container.querySelector('[data-chip="ENG-102"]');
		expect(text(titleChip)).toBe('ENG-102 Read rollups, write export file');
		expect(titleChip?.querySelector('.truncate')?.textContent).toContain('Read rollups');
		cleanup();

		const key = board(rows, 'key');
		const keyChip = key.container.querySelector('[data-chip="ENG-102"]');
		expect(text(keyChip)).toBe('ENG-102');
	});

	it('a chip with an unreadable commit time has no age', () => {
		const eng = ticketOf(KEPT, 'ENG-102');
		const broken = {
			...eng,
			commits: eng.commits.map((c, i) => (i ? c : { ...c, at: 'sometime' }))
		};
		const work: Work = { ...KEPT, tickets: KEPT.tickets.map((t) => (t === eng ? broken : t)) };
		const view = board(byRepo(work));
		expect(text(view.container.querySelector('[data-chip="ENG-102"]'))).toBe(
			'ENG-102 exporter'
		);
		cleanup();

		const none = board(byRepo(OLDER));
		expect(text(none.container.querySelector('[data-chip="ENG-123"]'))).toBe(
			'ENG-123 exporter'
		);
	});

	it('the roles table, row, columnheader, rowheader and cell are set', () => {
		const unread = { ...NOT_READ, key: 'ENG-150' };
		const view = board(byWork(KEPT, unread, ONE_REPO));
		const { container } = view;
		const table = container.querySelector('table');
		expect(table?.getAttribute('role')).toBe('table');
		expect(view.getByRole('table', { name: 'How far every ticket has got' })).toBe(table);
		expect(table?.querySelector('caption')?.classList.contains('sr-only')).toBe(true);
		for (const group of container.querySelectorAll('thead, tbody')) {
			expect(group.getAttribute('role')).toBe('rowgroup');
		}
		for (const tr of container.querySelectorAll('tr'))
			expect(tr.getAttribute('role')).toBe('row');
		const cols = container.querySelectorAll('th[scope="col"]');
		expect(cols).toHaveLength(5);
		for (const th of cols) expect(th.getAttribute('role')).toBe('columnheader');
		const rows = container.querySelectorAll('th[scope="row"]');
		expect(rows).toHaveLength(3);
		for (const th of rows) expect(th.getAttribute('role')).toBe('rowheader');
		expect(container.querySelectorAll('th')).toHaveLength(8);
		for (const td of container.querySelectorAll('td'))
			expect(td.getAttribute('role')).toBe('cell');
	});

	it('every cell sits under its header by position and by column index, whichever columns show', () => {
		const none = bare({ key: 'ENG-106', repo: 'infra' });
		const sets = [
			byRepo(KEPT),
			byRepo(withTickets(KEPT, [none])),
			byRepo(OLDER),
			byRepo(withTickets(OLDER, [none]))
		];
		for (const rows of sets) {
			const view = board(rows);
			const heads = view.getAllByRole('columnheader');
			expect(text(heads[0])).toBe('Name');
			expect(text(view.container.querySelector('thead tr > td'))).toBe('');
			const labels = new Map(heads.map((h) => [h.getAttribute('aria-colindex'), text(h)]));
			const headerRow = view.container.querySelector('thead tr');
			const indexes = (tr: Element | null | undefined) =>
				[...(tr?.children ?? [])].map((c) => c.getAttribute('aria-colindex'));
			const all = indexes(headerRow);
			expect(all).toEqual(all.map((_, i) => String(i + 1)));
			expect(view.getByRole('table').getAttribute('aria-colcount')).toBe(String(all.length));
			const bodyRows = view.container.querySelectorAll('tbody tr');
			expect(bodyRows.length).toBeGreaterThan(0);
			for (const tr of bodyRows) {
				expect(tr.children).toHaveLength(headerRow?.children.length ?? -1);
				expect(indexes(tr)).toEqual(all);
				expect(tr.querySelector('th')?.getAttribute('aria-colindex')).toBe('1');
				expect(
					tr.querySelector('[data-head]')?.closest('td')?.getAttribute('aria-colindex')
				).toBe('2');
				for (const cell of tr.querySelectorAll('[data-col]')) {
					const label = COLUMN_LABEL[cell.getAttribute('data-col') as Column];
					expect(labels.get(cell.getAttribute('aria-colindex'))).toBe(label);
				}
			}
			cleanup();
		}
	});

	it('a chip name holds everything the chip shows, then the stage', () => {
		const eng = ticketOf(KEPT, 'ENG-102');
		const name = (view: View, key: string) =>
			view.container.querySelector(`[data-chip="${key}"]`)?.getAttribute('aria-label');
		const plain = board(byRepo(KEPT), 'repo');
		expect(name(plain, 'ENG-102')).toBe(
			'ENG-102, Read rollups, write export file, exporter, 3 h ago, PR'
		);
		cleanup();

		const title = board(byRepo(KEPT), 'title');
		expect(name(title, 'ENG-102')).toBe('ENG-102, Read rollups, write export file, PR');
		cleanup();

		const broken = {
			...eng,
			commits: eng.commits.map((c, i) => (i ? c : { ...c, at: 'sometime' }))
		};
		const work: Work = { ...KEPT, tickets: KEPT.tickets.map((t) => (t === eng ? broken : t)) };
		const unreadable = board(byRepo(work), 'repo');
		expect(name(unreadable, 'ENG-102')).toBe(
			'ENG-102, Read rollups, write export file, exporter, PR'
		);
		cleanup();

		const withBranch = ticketOf(KEPT, 'ENG-103').branches;
		const none = withTickets(KEPT, [
			bare({ key: 'ENG-106', repo: 'infra' }),
			bare({ key: 'ENG-107', repo: 'infra', branches: withBranch })
		]);
		const expected = {
			repo: [
				'ENG-106, Plan ENG-106, infra, no branch, not started',
				'ENG-107, Plan ENG-107, infra, branch, no commits, not started'
			],
			title: [
				'ENG-106, Plan ENG-106, no branch, not started',
				'ENG-107, Plan ENG-107, branch, no commits, not started'
			],
			key: [
				'ENG-106, Plan ENG-106, no branch, not started',
				'ENG-107, Plan ENG-107, branch, no commits, not started'
			]
		} as const;
		for (const kind of ['repo', 'title', 'key'] as const) {
			const view = board(byRepo(none), kind);
			expect(name(view, 'ENG-106')).toBe(expected[kind][0]);
			expect(name(view, 'ENG-107')).toBe(expected[kind][1]);
			expect(view.getByRole('link', { name: expected[kind][0] })).toBeTruthy();
			cleanup();
		}
	});

	it('every chip carries its opener mark', () => {
		const view = board(byRepo(KEPT));
		for (const key of ['ENG-101', 'ENG-102', 'ENG-103', 'ENG-104']) {
			expect(
				view.container.querySelector(`[data-chip="${key}"]`)?.getAttribute('data-opener')
			).toBe(`chip:${key}`);
		}
	});

	it('a dimmed row is dimmed and the others are not', () => {
		const rows = byWork(KEPT, ONE_REPO).map((row, i) => ({ ...row, dimmed: i === 1 }));
		const { container } = board(rows);
		expect(container.querySelector('[data-row="ENG-100"]')?.className).not.toContain(
			'opacity-'
		);
		expect(container.querySelector('[data-row="ENG-140"]')?.className).toContain('opacity-');
	});

	it('narrow layout: a container, block rows, and a label in each cell that has chips', () => {
		const view = board(byRepo(KEPT));
		const { container } = view;
		expect(container.firstElementChild?.classList.contains('@container')).toBe(true);
		const row = container.querySelector('[data-row="exporter"]');
		expect(row?.className).toContain('@min-[720px]:grid');
		expect(container.querySelector('thead tr')?.className).toContain('sr-only');
		expect(container.querySelector('thead tr')?.className).toContain(
			'@min-[720px]:not-sr-only'
		);
		const filled = row?.querySelector('[data-col="pr"]');
		expect(text(filled?.querySelector('[data-col-label]'))).toBe('PR');
		expect(filled?.querySelector('[data-col-label]')?.getAttribute('aria-hidden')).toBe('true');
		const empty = row?.querySelector('[data-col="main"]');
		expect(empty?.querySelector('[data-col-label]')).toBeNull();
		expect(empty?.className).toContain('hidden');
		expect(empty?.className).toContain('@min-[720px]:block');
		expect(filled?.className).not.toContain('hidden');
	});

	it('a key-chip board is a table from 600 px; the other kinds from 720 px', () => {
		/** Every container width the board's classes switch at */
		const widths = (view: View) =>
			new Set(
				[...view.container.querySelectorAll('[class]')].flatMap((el) =>
					[...el.classList].flatMap((c) => c.match(/^@min-\[(\d+)px\]:/)?.[1] ?? [])
				)
			);
		const head = {
			key: 'minmax(6rem,8rem)',
			title: 'minmax(9rem,14rem)',
			repo: 'minmax(9rem,14rem)'
		};
		for (const [chip, at] of [
			['key', '600'],
			['title', '720'],
			['repo', '720']
		] as const) {
			const view = board(byRepo(OLDER), chip);
			expect([...widths(view)], chip).toEqual([at]);
			expect(view.container.innerHTML, chip).not.toContain('@min-[440px]:');
			const { container } = view;
			expect(container.querySelector('thead tr')?.className, chip).toContain(
				`@min-[${at}px]:not-sr-only`
			);
			expect(container.querySelector('thead tr')?.className, chip).toContain(
				`@min-[${at}px]:grid-cols-[${head[chip]}_repeat(var(--cols),minmax(0,1fr))]`
			);
			const row = container.querySelector('[data-row="exporter"]');
			expect(row?.className, chip).toContain(`@min-[${at}px]:grid`);
			expect(row?.className, chip).toContain(
				`@min-[${at}px]:grid-cols-[${head[chip]}_repeat(var(--cols),minmax(0,1fr))]`
			);
			const empty = row?.querySelector('[data-col="main"]');
			expect(empty?.className, chip).toContain(`@min-[${at}px]:block`);
			const filled = row?.querySelector('[data-col="dev"]');
			expect(filled?.querySelector('[data-col-label]')?.className, chip).toContain(
				`@min-[${at}px]:hidden`
			);
			cleanup();
		}
		// a Work that was not read, at the key width
		const none = board(byWork(NOT_READ), 'key');
		const cell = none.getByText('Stages not read').closest('[role="cell"]');
		expect(cell?.className).toContain('@min-[600px]:py-3');
		expect([...widths(none)]).toEqual(['600']);
		expect(none.container.innerHTML).not.toContain('@min-[440px]:');
	});

	it('a key-chip grid is tighter: cells and chips take less padding than the other kinds', () => {
		const padding = (chip: 'key' | 'title' | 'repo') => {
			const view = board(byRepo(OLDER), chip);
			const cell = view.container.querySelector('[data-col="dev"]');
			const found = {
				cell: cell?.className ?? '',
				chip: view.container.querySelector('[data-chip]')?.className ?? ''
			};
			cleanup();
			return found;
		};
		const key = padding('key');
		expect(key.cell).toContain('@min-[600px]:px-1.5');
		expect(key.chip).toContain('@min-[600px]:px-1.5');
		for (const chip of ['title', 'repo'] as const) {
			const other = padding(chip);
			expect(other.cell, chip).not.toMatch(/@min-\[\d+px\]:px-/);
			expect(other.chip, chip).not.toMatch(/@min-\[\d+px\]:px-/);
		}
	});

	it("a key chip's key does not wrap, at any width; other chips' keys are unchanged", () => {
		const keyOf = (chip: 'key' | 'title' | 'repo') => {
			const view = board(byRepo(OLDER), chip);
			const span = [...view.container.querySelectorAll('[data-chip="ENG-122"] span')].find(
				(s) => s.textContent?.trim() === 'ENG-122'
			);
			const found = span?.className ?? '';
			cleanup();
			return found;
		};
		expect(keyOf('key')).toContain('whitespace-nowrap');
		expect(keyOf('title')).not.toContain('whitespace-nowrap');
		expect(keyOf('repo')).not.toContain('whitespace-nowrap');
		expect(keyOf('repo')).toContain('[overflow-wrap:anywhere]');
	});

	it('key chips in a stacked cell sit side by side and wrap; other chips stack one per row', () => {
		const work = manyTickets(ONE_REPO, 'scheduler', 8);
		const list = (view: View) =>
			view.container.querySelector('[data-col="main"] [data-chip]')!.parentElement!;
		const key = board(byRepo(work), 'key');
		const keys = list(key).classList;
		expect(keys).toContain('flex');
		expect(keys).toContain('flex-wrap');
		expect(keys).not.toContain('flex-col');
		// as a table the cell is narrow again, so the chips stack
		expect(keys).toContain('@min-[600px]:flex-col');
		// the "+N" link sits in the same row of chips
		expect(list(key).contains(key.getByRole('link', { name: '2 more tickets, on main' }))).toBe(
			true
		);
		cleanup();
		for (const chip of ['title', 'repo'] as const) {
			const view = board(byRepo(work), chip);
			expect(list(view).classList, chip).toContain('flex-col');
			expect(list(view).classList, chip).not.toContain('flex-wrap');
			cleanup();
		}
	});

	it('a key-chip board keeps its roles, column indexes and names', () => {
		const rows = byWork(KEPT, NOT_READ, ONE_REPO).map((row, i) => ({
			...row,
			id: `${row.id}-${i}`
		}));
		const shape = (chip: 'key' | 'title') => {
			const view = board(rows, chip);
			const found = {
				roles: [...view.container.querySelectorAll('[role]')].map(
					(el) =>
						`${el.tagName}:${el.getAttribute('role')}:${el.getAttribute('aria-colindex')}`
				),
				names: [...view.container.querySelectorAll('[data-chip]')].map((c) =>
					c.getAttribute('aria-label')
				),
				openers: [...view.container.querySelectorAll('[data-chip]')].map((c) =>
					c.getAttribute('data-opener')
				),
				spans: [...view.container.querySelectorAll('[aria-colspan]')].map(
					(c) => `${c.getAttribute('colspan')}:${c.getAttribute('aria-colspan')}`
				),
				count: view.getByRole('table').getAttribute('aria-colcount'),
				headers: headers(view)
			};
			cleanup();
			return found;
		};
		const key = shape('key');
		const title = shape('title');
		expect(key.roles).toEqual(title.roles);
		expect(key.names).toEqual(title.names);
		expect(key.openers).toEqual(title.openers);
		expect(key.spans).toEqual(title.spans);
		expect(key.count).toBe(title.count);
		expect(key.headers).toEqual(title.headers);
	});
});
