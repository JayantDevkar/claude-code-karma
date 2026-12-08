import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, cleanup, fireEvent, waitFor } from '@testing-library/svelte';
import { tick } from 'svelte';
import type { Writable } from 'svelte/store';
import type { WorksResponse } from '$lib/api-types';
import { installMemoryStorage } from './fixtures/memory-storage';
import { WORK, unrecorded } from './fixtures/works-command-center';
import { IDS, KEPT, ONE_REPO, UNNAMED_LEAD, manyTickets } from './fixtures/works-chain';
import Harness from './fixtures/WorksPageHarness.svelte';

const env = vi.hoisted(() => ({ browser: false }));

vi.mock('$app/environment', () => ({
	get browser() {
		return env.browser;
	}
}));
vi.mock('$app/stores', async () => {
	const { writable } = await import('svelte/store');
	return { page: writable({ url: new URL('http://localhost/works'), params: {} }) };
});

const { page } = await import('$app/stores');

const NOW = Date.parse('2026-12-01T13:00:00Z');
const CLOSED = { ...WORK, key: 'ENG-300', title: 'Old export', closed: '2026-11-20' };

const answer = (works = [WORK]): WorksResponse => ({
	works,
	source: 'local-agent',
	detail: null,
	fetched_at: '2026-12-01T12:57:00Z'
});

function at(url: string) {
	(page as unknown as Writable<unknown>).set({ url: new URL(url), params: {} });
}

const shown = (container: HTMLElement) =>
	[...container.querySelectorAll('[data-work]')].map((a) => a.getAttribute('data-work'));

beforeEach(() => {
	env.browser = false;
	at('http://localhost/works');
	installMemoryStorage();
});

afterEach(() => {
	cleanup();
	vi.unstubAllGlobals();
});

describe('works page: states', () => {
	it('shows a skeleton while the first answer is on its way', () => {
		const { getByRole, queryByText } = render(Harness, {
			props: { res: null, status: 'loading', now: NOW }
		});
		expect(getByRole('status', { name: 'Loading Works' })).toBeTruthy();
		expect(queryByText('Could not load Works')).toBeNull();
	});

	it('says so when the API did not answer', () => {
		const { getByText, container } = render(Harness, {
			props: { res: null, status: 'down', now: NOW }
		});
		expect(getByText('Could not load Works')).toBeTruthy();
		expect(container.querySelector('[aria-label="Needs you"]')).toBeNull();
	});

	it('says so when there are no Works', () => {
		const { getByText } = render(Harness, {
			props: { res: answer([]), status: 'ready', now: NOW }
		});
		expect(getByText('No open Works')).toBeTruthy();
	});

	it('puts what waits on you above the Works', () => {
		const { getByText, container } = render(Harness, {
			props: { res: answer(), status: 'ready', now: NOW }
		});
		expect(getByText('All work')).toBeTruthy();
		expect(getByText('1 Work open · 2 things wait on you')).toBeTruthy();
		const needs = container.querySelector('[aria-label="Needs you"]')!;
		const row = container.querySelector('[data-work]')!;
		expect(needs.compareDocumentPosition(row) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
		expect(container.querySelector('[aria-label="Done for you in dev"]')).not.toBeNull();
	});

	it('names only the Work whose next steps are unknown, and still lists the others', () => {
		const unknown = {
			...WORK,
			key: 'ENG-200',
			title: 'Second export',
			next_known: false,
			steps: WORK.steps.map((s) => ({ ...s, ready: false }))
		};
		const { getByText, queryByText, container } = render(Harness, {
			props: { res: answer([WORK, unknown]), status: 'ready', now: NOW }
		});
		expect(container.querySelectorAll('[data-need-word]')).toHaveLength(2);
		expect(
			getByText(
				'local-agent did not say which steps are next for ENG-200, so its steps are not listed here.'
			)
		).toBeTruthy();
		expect(queryByText(/ENG-100, so/)).toBeNull();
		expect(queryByText(/nothing is listed here/)).toBeNull();
	});

	it('does not name a Work that has only checks recorded, which are not steps to take', () => {
		const checksOnly = {
			...WORK,
			key: 'ENG-200',
			title: 'Second export',
			next_known: false,
			steps: WORK.steps.filter((s) => s.kind === 'check')
		};
		const { queryByText } = render(Harness, {
			props: { res: answer([WORK, checksOnly]), status: 'ready', now: NOW }
		});
		expect(queryByText(/did not say which steps are next/)).toBeNull();
	});

	it('leaves how old the page is, and Refresh, to the bar every layer shares', () => {
		const { queryByRole, queryByText, getByRole } = render(Harness, {
			props: { res: answer(), status: 'ready', now: NOW }
		});
		expect(queryByRole('button', { name: 'Refresh' })).toBeNull();
		expect(queryByText(/^Read /)).toBeNull();
		expect(getByRole('link', { name: 'Show closed' })).toBeTruthy();
	});
});

describe('works page: closed Works', () => {
	it('leaves closed Works out unless asked, without asking for them', () => {
		const loadClosed = vi.fn();
		const { container } = render(Harness, {
			props: {
				res: answer([WORK, CLOSED]),
				status: 'ready',
				now: NOW,
				hasClosed: true,
				loadClosed
			}
		});
		expect(shown(container)).toEqual(['ENG-100']);
		expect(loadClosed).not.toHaveBeenCalled();
	});

	it('shows closed Works after the open ones, dimmed, when they are already in', async () => {
		at('http://localhost/works?closed=1');
		const loadClosed = vi.fn();
		const { container, getByRole } = render(Harness, {
			props: {
				res: answer([CLOSED, WORK]),
				status: 'ready',
				now: NOW,
				hasClosed: true,
				loadClosed
			}
		});
		await tick();
		expect(shown(container)).toEqual(['ENG-100', 'ENG-300']);
		expect(container.querySelector('tr[data-row="ENG-300"]')?.classList).toContain(
			'opacity-70'
		);
		expect(container.querySelector('tr[data-row="ENG-100"]')?.classList).not.toContain(
			'opacity-70'
		);
		expect(getByRole('link', { name: 'Hide closed' }).getAttribute('href')).toBe('/works');
		expect(loadClosed).not.toHaveBeenCalled();
	});

	it('loads them once, shows the control as busy, and never asks again while it waits', async () => {
		at('http://localhost/works?closed=1');
		let release!: (arrived: boolean) => void;
		const loadClosed = vi.fn(() => new Promise<boolean>((resolve) => (release = resolve)));
		const { getByRole } = render(Harness, {
			props: { res: answer(), status: 'ready', now: NOW, loadClosed }
		});
		await tick();
		const control = () => getByRole('link', { name: 'Hide closed' });
		expect(loadClosed).toHaveBeenCalledTimes(1);
		expect(control().getAttribute('aria-busy')).toBe('true');

		at('http://localhost/works');
		await tick();
		at('http://localhost/works?closed=1');
		await tick();
		expect(loadClosed).toHaveBeenCalledTimes(1);

		release(true);
		await waitFor(() => expect(control().getAttribute('aria-busy')).toBe('false'));
		expect(loadClosed).toHaveBeenCalledTimes(1);
	});

	it('says so, and keeps what is on screen, when they could not be loaded', async () => {
		at('http://localhost/works?closed=1');
		const loadClosed = vi.fn().mockResolvedValue(false);
		const { getByText, queryByText, container } = render(Harness, {
			props: { res: answer(), status: 'ready', now: NOW, loadClosed }
		});
		await waitFor(() => expect(getByText('Could not load closed Works')).toBeTruthy());
		expect(shown(container)).toEqual(['ENG-100']);
		expect(loadClosed).toHaveBeenCalledTimes(1);

		at('http://localhost/works');
		await tick();
		expect(queryByText('Could not load closed Works')).toBeNull();
	});
});

describe('works page: since you last looked', () => {
	const seen = () =>
		localStorage.setItem(
			'karma:works:seen',
			JSON.stringify({ 'ENG-100': '2026-12-01T11:00:00Z' })
		);

	it('reads when each Work was last looked at, in the browser', () => {
		seen();
		env.browser = true;
		const { getByText } = render(Harness, {
			props: { res: answer(), status: 'ready', now: NOW }
		});
		expect(getByText('Since you last looked: 1 task, 1 decision, 4 steps')).toBeTruthy();
	});

	it('reads nothing on the server', () => {
		seen();
		const { queryByText } = render(Harness, {
			props: { res: answer(), status: 'ready', now: NOW }
		});
		expect(queryByText(/Since you last looked/)).toBeNull();
	});
});

describe('works page: the board', () => {
	const BOARD_NOW = Date.parse('2026-12-06T14:00:00Z');
	const props = (works: WorksResponse['works'], now = BOARD_NOW) => ({
		props: { res: answer(works), status: 'ready' as const, now }
	});
	const text = (el: Element | null | undefined) =>
		el?.textContent?.replace(/\s+/g, ' ').trim() ?? '';

	it('one board, a row per open Work, chips with repo and age', () => {
		const { container, getByRole } = render(Harness, props([KEPT, ONE_REPO]));
		expect(container.querySelectorAll('table')).toHaveLength(1);
		expect(
			[...container.querySelectorAll('tr[data-row]')].map((r) => r.getAttribute('data-row'))
		).toEqual(['ENG-100', 'ENG-140']);
		expect(
			getByRole('link', { name: 'ENG-100 Hourly counts export' }).getAttribute('href')
		).toBe('/works/ENG-100');
		const chip = getByRole('link', {
			name: 'ENG-101, Emit hourly rollups, collector, 2 d ago, on main'
		});
		expect(chip.getAttribute('href')).toBe('/works/ENG-100/collector/ENG-101');
		expect(chip.closest('tr')?.getAttribute('data-row')).toBe('ENG-100');
		expect(text(chip)).toBe('ENG-101 collector · 2 d ago');
		const scheduler = container.querySelector('tr[data-row="ENG-140"]')!;
		expect(
			[...scheduler.querySelectorAll('[data-chip]')].map((c) => c.getAttribute('data-chip'))
		).toEqual(['ENG-144', 'ENG-143', 'ENG-141', 'ENG-142']);
		expect(container.querySelectorAll('a a')).toHaveLength(0);
	});

	it('"+N" in a crowded cell still goes to the Work', () => {
		const work = manyTickets(KEPT, 'exporter', 8);
		const { getByRole } = render(Harness, props([work]));
		const more = getByRole('link', { name: '2 more tickets, PR' });
		expect(more.getAttribute('href')).toBe('/works/ENG-100');
	});

	it("names a lead the record leaves unnamed by its leading session's id, with its state", () => {
		const { container, getByText } = render(Harness, props([UNNAMED_LEAD]));
		const row = container.querySelector('tr[data-row="ENG-140"]')!;
		expect(row.contains(getByText(`${IDS.schedNight.slice(0, 8)} · busy`))).toBe(true);
	});

	it('names each row for assistive technology by its key and title', () => {
		const { container } = render(Harness, props([KEPT]));
		expect(text(container.querySelector('tr[data-row="ENG-100"] [role="rowheader"]'))).toBe(
			'ENG-100 Hourly counts export'
		);
	});

	it('shows the lead as recorded beside the state chip, which says Lead busy with no agent', () => {
		const { container, getByText } = render(Harness, props([KEPT, ONE_REPO]));
		const row = container.querySelector('tr[data-row="ENG-140"]')!;
		expect(ONE_REPO.peers).toEqual([]);
		expect(text(row.querySelector('[data-tone]'))).toBe('Lead busy');
		expect(getByText('sched-night · busy')).toBeTruthy();
		expect(getByText('export-lead · idle')).toBeTruthy();
	});

	it('a closed Work is a dimmed row that reads "Closed" and shows no lead state', async () => {
		at('http://localhost/works?closed=1');
		const closed = { ...ONE_REPO, key: 'ENG-150', title: 'Old clean-up', closed: '2026-12-04' };
		const { container, getByText } = render(Harness, {
			props: { ...props([closed, KEPT]).props, hasClosed: true }
		});
		await tick();
		const row = container.querySelector('tr[data-row="ENG-150"]')!;
		expect(row.classList).toContain('opacity-70');
		expect(container.querySelector('tr[data-row="ENG-100"]')?.classList).not.toContain(
			'opacity-70'
		);
		expect(text(row.querySelector('[data-tone]'))).toBe('Closed');
		expect(text(row)).not.toMatch(/busy/);
		expect(getByText('export-lead · idle')).toBeTruthy();
		expect(shown(container)).toEqual(['ENG-100', 'ENG-150']);
	});

	it('the head keeps since-you-last-looked, the checks line and the unreadable warning', () => {
		localStorage.setItem(
			'karma:works:seen',
			JSON.stringify({ 'ENG-100': '2026-12-06T09:00:00Z' })
		);
		env.browser = true;
		const work = {
			...KEPT,
			brief: {
				before: 'Counts are hourly.',
				after: 'Counts export on the hour.',
				at: '2026-12-02T10:00:00Z'
			},
			problems: ['1 step in the record could not be read']
		};
		const { getByText, container } = render(Harness, props([work]));
		const head = container.querySelector('tr[data-row="ENG-100"] [data-work]')!.closest('td')!;
		expect(head.contains(getByText('Since you last looked: 1 task, 3 steps'))).toBe(true);
		expect(head.contains(getByText('0 of 1 check proven'))).toBe(true);
		expect(head.contains(getByText('Record partly unreadable (1)'))).toBe(true);
		expect(head.contains(getByText('Counts export on the hour.'))).toBe(true);
	});

	it('there is no repo strip and no PR count line', () => {
		const other = { ...unrecorded(), key: 'ENG-200', title: 'Second export' };
		const { container, queryByText } = render(Harness, props([WORK, other]));
		expect(container.querySelector('[data-repo-strip]')).toBeNull();
		expect(container.querySelector('[data-repo-more]')).toBeNull();
		expect(container.querySelector('[data-repo-dot]')).toBeNull();
		expect(queryByText(/PRs? open/)).toBeNull();
		expect(queryByText(/PRs not read/)).toBeNull();
		expect(queryByText(/with no branch yet/)).toBeNull();
		expect(queryByText(/Brief recorded/)).toBeNull();
		expect(queryByText('No brief recorded yet')).toBeNull();
	});

	it('the loading state is a board-shaped placeholder', () => {
		const { getByRole } = render(Harness, {
			props: { res: null, status: 'loading', now: NOW }
		});
		const loading = getByRole('status', { name: 'Loading Works' });
		expect(loading.getAttribute('aria-busy')).toBe('true');
		expect(loading.querySelectorAll('[data-skeleton-head]')).toHaveLength(1);
		expect(loading.querySelectorAll('[data-skeleton-row]').length).toBeGreaterThanOrEqual(3);
		expect(loading.querySelector('.h-32')).toBeNull();
	});
});
