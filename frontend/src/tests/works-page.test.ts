import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, cleanup, fireEvent, waitFor } from '@testing-library/svelte';
import { tick } from 'svelte';
import type { Writable } from 'svelte/store';
import type { WorksResponse } from '$lib/api-types';
import { installMemoryStorage } from './fixtures/memory-storage';
import { WORK } from './fixtures/works-command-center';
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
		expect(container.querySelector('[data-work="ENG-300"]')?.classList).toContain('opacity-70');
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
