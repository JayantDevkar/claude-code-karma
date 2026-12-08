import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, cleanup, fireEvent } from '@testing-library/svelte';
import { tick } from 'svelte';
import type { Writable } from 'svelte/store';
import type { WorksResponse } from '$lib/api-types';
import { keepAnswer, lastAnswer } from '$lib/utils/works-context';
import { WORK } from './fixtures/works-command-center';
import Harness from './fixtures/WorksLayoutHarness.svelte';

const env = vi.hoisted(() => ({ browser: false }));

vi.mock('$app/environment', () => ({
	get browser() {
		return env.browser;
	}
}));
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));
vi.mock('$app/stores', async () => {
	const { writable } = await import('svelte/store');
	return { page: writable({ url: new URL('http://localhost/works'), params: {} }) };
});

const { goto } = await import('$app/navigation');
const { page } = await import('$app/stores');
const { commandPalette } = await import('$lib/stores/commandPalette');

const answer = (over: Partial<WorksResponse> = {}): WorksResponse => ({
	works: [WORK],
	source: 'local-agent',
	detail: null,
	fetched_at: '2026-12-07T10:00:00Z',
	...over
});

function at(pathname: string, params: Record<string, string> = {}) {
	(page as unknown as Writable<unknown>).set({
		url: new URL(`http://localhost${pathname}`),
		params
	});
}

function esc(init: KeyboardEventInit = {}) {
	const event = new KeyboardEvent('keydown', {
		key: 'Escape',
		bubbles: true,
		cancelable: true,
		...init
	});
	window.dispatchEvent(event);
	return event;
}

async function settle() {
	await vi.advanceTimersByTimeAsync(0);
	await tick();
}

let fetchMock: ReturnType<typeof vi.fn>;

const reply = (body: unknown, ok = true) => ({ ok, json: async () => body });

beforeEach(() => {
	vi.useFakeTimers();
	fetchMock = vi.fn().mockResolvedValue(reply(answer()));
	vi.stubGlobal('fetch', fetchMock);
	vi.mocked(goto).mockClear();
	env.browser = false;
	at('/works');
});

afterEach(() => {
	cleanup();
	vi.useRealTimers();
	vi.unstubAllGlobals();
	commandPalette.close();
	document.body.innerHTML = '';
});

describe('works layout: Esc', () => {
	const open = (escTaker = false) =>
		render(Harness, { props: { data: { works: Promise.resolve(answer()) }, escTaker } });
	/** Esc, then the rest of the event's listeners, then the layout's decision */
	async function escAndWait(init: KeyboardEventInit = {}) {
		const event = esc(init);
		await vi.advanceTimersByTimeAsync(0);
		return event;
	}

	it('goes up from a Work to all work, with the plain call', async () => {
		at('/works/ENG-100', { key: 'ENG-100' });
		open();
		await escAndWait();
		expect(goto).toHaveBeenCalledTimes(1);
		expect(goto).toHaveBeenCalledWith('/works');
	});

	it('closes a repo panel without moving the window, like the Back link', async () => {
		at('/works/ENG-100/infra', { key: 'ENG-100', repo: 'infra' });
		open();
		await escAndWait();
		expect(goto).toHaveBeenCalledTimes(1);
		expect(goto).toHaveBeenCalledWith('/works/ENG-100', { noScroll: true });
	});

	it('closes a ticket panel without moving the window', async () => {
		at('/works/ENG-100/infra/ENG-104', { key: 'ENG-100', repo: 'infra', ticket: 'ENG-104' });
		open();
		await escAndWait();
		expect(goto).toHaveBeenCalledTimes(1);
		expect(goto).toHaveBeenCalledWith('/works/ENG-100/infra', { noScroll: true });
	});

	it('ignores a trailing slash when it decides', async () => {
		at('/works/ENG-100/infra/', { key: 'ENG-100', repo: 'infra' });
		open();
		await escAndWait();
		expect(goto).toHaveBeenCalledWith('/works/ENG-100', { noScroll: true });
	});

	it('does nothing on the top layer', async () => {
		open();
		await escAndWait();
		expect(goto).not.toHaveBeenCalled();
	});

	it('ignores other keys and keys already handled', async () => {
		at('/works/ENG-100', { key: 'ENG-100' });
		open();
		await escAndWait({ key: 'Enter' });
		const handled = new KeyboardEvent('keydown', { key: 'Escape', cancelable: true });
		handled.preventDefault();
		window.dispatchEvent(handled);
		await vi.advanceTimersByTimeAsync(0);
		expect(goto).not.toHaveBeenCalled();
	});

	it('leaves Esc to a field being typed in', async () => {
		at('/works/ENG-100', { key: 'ENG-100' });
		const { container } = open();
		const input = document.createElement('input');
		container.append(input);
		input.focus();
		await escAndWait();
		expect(goto).not.toHaveBeenCalled();
	});

	it('leaves Esc to the command palette, even when the palette closes on the same key', async () => {
		at('/works/ENG-100', { key: 'ENG-100' });
		open();
		commandPalette.open();
		esc();
		commandPalette.close();
		await vi.advanceTimersByTimeAsync(0);
		expect(goto).not.toHaveBeenCalled();
	});

	it.each(['dialog', 'alertdialog'])('leaves Esc to an open %s', async (role) => {
		at('/works/ENG-100', { key: 'ENG-100' });
		open();
		const box = document.createElement('div');
		box.setAttribute('role', role);
		document.body.append(box);
		esc();
		box.remove();
		await vi.advanceTimersByTimeAsync(0);
		expect(goto).not.toHaveBeenCalled();
	});

	it('stops listening once the layout is gone', async () => {
		at('/works/ENG-100', { key: 'ENG-100' });
		const { unmount } = open();
		unmount();
		await escAndWait();
		expect(goto).not.toHaveBeenCalled();
	});

	it('does not go up when the layout is gone before it decides', async () => {
		at('/works/ENG-100', { key: 'ENG-100' });
		const { unmount } = open();
		esc();
		unmount();
		await vi.advanceTimersByTimeAsync(0);
		expect(goto).not.toHaveBeenCalled();
	});

	it('runs after a handler that was added earlier and marks Esc handled', async () => {
		const earlier = (e: KeyboardEvent) => e.preventDefault();
		window.addEventListener('keydown', earlier);
		at('/works/ENG-100', { key: 'ENG-100' });
		open();
		await escAndWait();
		window.removeEventListener('keydown', earlier);
		expect(goto).not.toHaveBeenCalled();
	});

	it('respects a handler added after the layout that marks Esc handled', async () => {
		at('/works/ENG-100', { key: 'ENG-100' });
		open();
		const later = (e: KeyboardEvent) => e.preventDefault();
		window.addEventListener('keydown', later);
		await escAndWait();
		window.removeEventListener('keydown', later);
		expect(goto).not.toHaveBeenCalled();
	});

	it('respects a handler on the document that marks Esc handled', async () => {
		at('/works/ENG-100', { key: 'ENG-100' });
		open();
		const onDocument = (e: KeyboardEvent) => e.preventDefault();
		document.addEventListener('keydown', onDocument);
		document.body.dispatchEvent(
			new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true })
		);
		await vi.advanceTimersByTimeAsync(0);
		document.removeEventListener('keydown', onDocument);
		expect(goto).not.toHaveBeenCalled();
	});

	it('respects a sibling rendered after the layout whose window handler marks Esc handled', async () => {
		at('/works/ENG-100', { key: 'ENG-100' });
		open(true);
		await escAndWait();
		expect(goto).not.toHaveBeenCalled();
	});

	it('gives focus to the node of the repo whose panel it closed', async () => {
		at('/works/ENG-100/infra', { key: 'ENG-100', repo: 'infra' });
		open();
		const nodes = ['collector', 'infra'].map((repo) => {
			const a = document.createElement('a');
			a.href = `/works/ENG-100/${repo}`;
			a.dataset.repo = repo;
			document.body.append(a);
			return a;
		});
		await escAndWait();
		await tick();
		expect(document.activeElement).toBe(nodes[1]);
	});

	it('leaves focus to the panel when it goes from a ticket to its repo', async () => {
		at('/works/ENG-100/infra/ENG-104', { key: 'ENG-100', repo: 'infra', ticket: 'ENG-104' });
		open();
		const node = document.createElement('a');
		node.dataset.repo = 'infra';
		document.body.append(node);
		await escAndWait();
		await tick();
		expect(document.activeElement).not.toBe(node);
	});

	const workPage = () => at('/works/ENG-100', { key: 'ENG-100' });
	const panelOf = (repo: string, ticket?: string) =>
		at(`/works/ENG-100/${repo}${ticket ? `/${ticket}` : ''}`, {
			key: 'ENG-100',
			repo,
			...(ticket ? { ticket } : {})
		});

	/** Links on the Work page that open panels; the router takes each click, as SvelteKit does */
	function openers() {
		const link = (opener: string, href: string, data: Record<string, string> = {}) => {
			const a = document.createElement('a');
			a.href = href;
			a.dataset.opener = opener;
			Object.assign(a.dataset, data);
			a.addEventListener('click', (e) => e.preventDefault());
			document.body.append(a);
			return a;
		};
		return {
			collector: link('repo:collector', '/works/ENG-100/collector', { repo: 'collector' }),
			infra: link('repo:infra', '/works/ENG-100/infra', { repo: 'infra' }),
			ticket: link('ticket:ENG-104', '/works/ENG-100/infra/ENG-104', {
				ticketLink: 'ENG-104'
			}),
			chip: link('chip:ENG-104', '/works/ENG-100/infra/ENG-104', { chip: 'ENG-104' })
		};
	}

	it('closing a ticket panel opened from a ticket link gives focus back to that link', async () => {
		workPage();
		open();
		const links = openers();
		// any opener, not only the map's: a chip on the board too
		for (const from of [links.ticket, links.chip]) {
			workPage();
			await tick();
			await fireEvent.click(from);
			panelOf('infra', 'ENG-104');
			await escAndWait();
			expect(goto).toHaveBeenLastCalledWith('/works/ENG-100/infra', { noScroll: true });
			panelOf('infra');
			await escAndWait();
			await tick();
			expect(goto).toHaveBeenLastCalledWith('/works/ENG-100', { noScroll: true });
			expect(document.activeElement).toBe(from);
			from.blur();
		}
	});

	it('closing a repo panel gives focus back to its repo link, as before', async () => {
		workPage();
		open();
		const links = openers();
		await fireEvent.click(links.infra);
		panelOf('infra');
		await escAndWait();
		await tick();
		expect(document.activeElement).toBe(links.infra);
		links.infra.blur();
		// a ticket panel left by its Back link, then a panel opened by a link that is no opener
		workPage();
		await tick();
		await fireEvent.click(links.ticket);
		panelOf('infra', 'ENG-104');
		await tick();
		workPage();
		await tick();
		panelOf('collector');
		await escAndWait();
		await tick();
		expect(document.activeElement).toBe(links.collector);
		links.collector.blur();
		// an opener no longer on the page
		workPage();
		await tick();
		await fireEvent.click(links.ticket);
		links.ticket.remove();
		panelOf('infra');
		await escAndWait();
		await tick();
		expect(document.activeElement).toBe(links.infra);
	});

	it('going from a ticket to its repo panel still moves no focus', async () => {
		workPage();
		open();
		const links = openers();
		await fireEvent.click(links.ticket);
		panelOf('infra', 'ENG-104');
		const heading = document.createElement('h2');
		heading.tabIndex = -1;
		document.body.append(heading);
		heading.focus();
		await escAndWait();
		await tick();
		expect(goto).toHaveBeenCalledWith('/works/ENG-100/infra', { noScroll: true });
		expect(document.activeElement).toBe(heading);
		// what a later close needs is kept
		panelOf('infra');
		await escAndWait();
		await tick();
		expect(document.activeElement).toBe(links.ticket);
	});
});

describe('works layout: how old the page is', () => {
	const open = () => render(Harness, { props: { data: { works: Promise.resolve(answer()) } } });

	it('says when the answer was read, with a Refresh button, on a layer-2 path', async () => {
		vi.setSystemTime(new Date('2026-12-07T10:03:00Z'));
		at('/works/ENG-100', { key: 'ENG-100' });
		const { getByText, getByRole } = open();
		await settle();
		expect(getByText('Read 3 min ago')).toBeTruthy();
		const button = getByRole('button', { name: 'Refresh' });
		expect(button.classList).toContain('min-h-11');
		await fireEvent.click(button);
		await settle();
		expect(fetchMock.mock.calls[0][0]).toMatch(/\/works\?refresh=true$/);
	});

	it('says it could not refresh after a failed poll, keeps what is on screen, and clears on a good one', async () => {
		vi.setSystemTime(new Date('2026-12-07T10:03:00Z'));
		at('/works/ENG-100/infra', { key: 'ENG-100', repo: 'infra' });
		const { container, getByText, queryByText } = open();
		await settle();
		const text = (id: string) => container.querySelector(`[data-testid="${id}"]`)?.textContent;
		expect(queryByText('Could not refresh')).toBeNull();
		expect(text('stale')).toBe('false');

		fetchMock.mockRejectedValueOnce(new Error('down'));
		await vi.advanceTimersByTimeAsync(30_000);
		const note = getByText('Could not refresh');
		expect(note.className).toContain('--warning');
		expect(text('stale')).toBe('true');
		expect([text('status'), text('count')]).toEqual(['ready', '1']);
		expect(getByText(/^Read \d+ min ago$/)).toBeTruthy();

		await vi.advanceTimersByTimeAsync(30_000);
		expect(queryByText('Could not refresh')).toBeNull();
		expect(text('stale')).toBe('false');
	});

	it('says it could not refresh when Refresh gets an error status', async () => {
		at('/works', {});
		const { getByRole, getByText } = open();
		await settle();
		fetchMock.mockResolvedValueOnce(reply({}, false));
		await fireEvent.click(getByRole('button', { name: 'Refresh' }));
		await settle();
		expect(getByText('Could not refresh')).toBeTruthy();
	});
});

describe('works layout: the shared answer', () => {
	const text = (container: HTMLElement, id: string) =>
		container.querySelector(`[data-testid="${id}"]`)?.textContent;

	it('is loading, then ready with the streamed answer', async () => {
		const { container } = render(Harness, {
			props: { data: { works: Promise.resolve(answer()) } }
		});
		expect(text(container, 'status')).toBe('loading');
		await settle();
		expect(text(container, 'status')).toBe('ready');
		expect(text(container, 'count')).toBe('1');
		expect(text(container, 'joined')).toBe('true');
		expect(text(container, 'found')).toBe('ENG-100');
		expect(fetchMock).not.toHaveBeenCalled();
	});

	it('is down when the API did not answer', async () => {
		const { container } = render(Harness, {
			props: { data: { works: Promise.resolve(null) } }
		});
		await settle();
		expect(text(container, 'status')).toBe('down');
		expect(text(container, 'count')).toBe('-1');
	});

	it('shows the notice only for records', async () => {
		const { container } = render(Harness, {
			props: {
				data: {
					works: Promise.resolve(answer({ source: 'records', detail: 'Peers not asked' }))
				}
			}
		});
		await settle();
		expect(container.textContent).toContain('Peers not asked');
		expect(text(container, 'joined')).toBe('false');
	});

	it('polls every 30 s, keeps what is on screen when a poll fails, and stops on destroy', async () => {
		const { container, unmount } = render(Harness, {
			props: { data: { works: Promise.resolve(answer()) } }
		});
		await settle();
		fetchMock.mockResolvedValueOnce(
			reply(answer({ works: [WORK, { ...WORK, key: 'ENG-200' }] }))
		);
		await vi.advanceTimersByTimeAsync(30_000);
		expect(fetchMock).toHaveBeenCalledTimes(1);
		expect(fetchMock.mock.calls[0][0]).toMatch(/\/works$/);
		expect(text(container, 'count')).toBe('2');

		fetchMock.mockRejectedValueOnce(new Error('down'));
		await vi.advanceTimersByTimeAsync(30_000);
		expect(fetchMock).toHaveBeenCalledTimes(2);
		expect(text(container, 'count')).toBe('2');
		expect(text(container, 'status')).toBe('ready');

		unmount();
		await vi.advanceTimersByTimeAsync(120_000);
		expect(fetchMock).toHaveBeenCalledTimes(2);
	});

	it('does not start a poll while one is still waiting', async () => {
		render(Harness, { props: { data: { works: Promise.resolve(answer()) } } });
		await settle();
		fetchMock.mockReturnValueOnce(new Promise(() => {}));
		await vi.advanceTimersByTimeAsync(90_000);
		expect(fetchMock).toHaveBeenCalledTimes(1);
	});

	it('drops an answer to an earlier question that arrives after a later one', async () => {
		const { container, getByText } = render(Harness, {
			props: { data: { works: Promise.resolve(answer()) } }
		});
		await settle();
		let first: (v: unknown) => void = () => {};
		fetchMock.mockReturnValueOnce(new Promise((resolve) => (first = resolve)));
		await fireEvent.click(getByText('refresh'));
		fetchMock.mockResolvedValueOnce(
			reply(answer({ works: [WORK, { ...WORK, key: 'ENG-200' }] }))
		);
		await fireEvent.click(getByText('closed'));
		await settle();
		expect(text(container, 'count')).toBe('2');
		first(reply(answer()));
		await settle();
		expect(text(container, 'count')).toBe('2');
		expect(text(container, 'refreshing')).toBe('false');
	});

	it('asks with refresh=true, and loads closed Works once, which later polls keep while they are shown', async () => {
		at('/works?closed=1');
		const { container, getByText } = render(Harness, {
			props: { data: { works: Promise.resolve(answer()) } }
		});
		await settle();

		await fireEvent.click(getByText('refresh'));
		await settle();
		expect(fetchMock.mock.calls[0][0]).toMatch(/\/works\?refresh=true$/);
		expect(text(container, 'refreshing')).toBe('false');
		expect(text(container, 'closed')).toBe('false');

		await fireEvent.click(getByText('closed'));
		await settle();
		expect(fetchMock.mock.calls[1][0]).toMatch(/\/works\?all=true$/);
		expect(text(container, 'closed')).toBe('true');

		await vi.advanceTimersByTimeAsync(30_000);
		expect(fetchMock.mock.calls[2][0]).toMatch(/\/works\?all=true$/);

		await fireEvent.click(getByText('refresh'));
		await settle();
		expect(fetchMock.mock.calls[3][0]).toMatch(/\/works\?all=true&refresh=true$/);
	});

	it.each([
		['rejects', () => fetchMock.mockRejectedValueOnce(new Error('too slow'))],
		['answers not ok', () => fetchMock.mockResolvedValueOnce(reply({}, false))]
	])('goes back to open Works when the request for closed Works %s', async (_name, failNext) => {
		const { container, getByText } = render(Harness, {
			props: { data: { works: Promise.resolve(answer()) } }
		});
		await settle();

		failNext();
		await fireEvent.click(getByText('closed'));
		await settle();
		expect(fetchMock.mock.calls[0][0]).toMatch(/\/works\?all=true$/);
		expect(text(container, 'count')).toBe('1');
		expect(text(container, 'closed')).toBe('false');

		await vi.advanceTimersByTimeAsync(30_000);
		expect(fetchMock.mock.calls[1][0]).toMatch(/\/works$/);
		await fireEvent.click(getByText('refresh'));
		await settle();
		expect(fetchMock.mock.calls[2][0]).toMatch(/\/works\?refresh=true$/);
	});

	it('keeps the answer for the next visit in the browser only', async () => {
		render(Harness, { props: { data: { works: Promise.resolve(answer()) } } });
		await settle();
		expect(lastAnswer()).toBeNull();
		cleanup();

		env.browser = true;
		render(Harness, { props: { data: { works: Promise.resolve(answer()) } } });
		await settle();
		expect(lastAnswer()?.works).toHaveLength(1);
		cleanup();

		keepAnswer(answer({ works: [WORK, { ...WORK, key: 'ENG-300' }] }));
		const { container } = render(Harness, {
			props: { data: { works: new Promise<WorksResponse | null>(() => {}) } }
		});
		expect(text(container, 'status')).toBe('ready');
		expect(text(container, 'count')).toBe('2');
	});

	it('keeps closed Works from an earlier visit on screen and asks for them again, while they are shown', async () => {
		env.browser = true;
		at('/works?closed=1');
		keepAnswer(answer({ works: [WORK, { ...WORK, key: 'ENG-400', closed: '2026-12-01' }] }));
		const { container } = render(Harness, {
			props: { data: { works: Promise.resolve(answer()) } }
		});
		await settle();
		expect(fetchMock.mock.calls[0][0]).toMatch(/\/works\?all=true$/);
		expect(text(container, 'closed')).toBe('true');
	});

	it('takes the open Works and asks for no closed ones when an earlier visit had them but this page does not show them', async () => {
		env.browser = true;
		keepAnswer(answer({ works: [WORK, { ...WORK, key: 'ENG-400', closed: '2026-12-01' }] }));
		const { container } = render(Harness, {
			props: { data: { works: Promise.resolve(answer()) } }
		});
		await settle();
		expect(fetchMock).not.toHaveBeenCalled();
		expect([text(container, 'count'), text(container, 'closed')]).toEqual(['1', 'false']);
		await vi.advanceTimersByTimeAsync(30_000);
		expect(fetchMock.mock.calls[0][0]).toMatch(/\/works$/);
	});
});

describe('works layout: asking for closed Works only while they are wanted', () => {
	const CLOSED = { ...WORK, key: 'ENG-400', closed: '2026-12-01' };
	const lastUrl = () => fetchMock.mock.calls[fetchMock.mock.calls.length - 1][0] as string;

	async function visitClosedWork() {
		at('/works/ENG-400', { key: 'ENG-400' });
		const view = render(Harness, { props: { data: { works: Promise.resolve(answer()) } } });
		await settle();
		fetchMock.mockResolvedValueOnce(reply(answer({ works: [WORK, CLOSED] })));
		await fireEvent.click(view.getByText('closed'));
		await settle();
		expect(lastUrl()).toMatch(/\/works\?all=true$/);
		return view;
	}

	it('keeps asking for them while a closed Work is open', async () => {
		await visitClosedWork();
		await vi.advanceTimersByTimeAsync(30_000);
		expect(lastUrl()).toMatch(/\/works\?all=true$/);
	});

	it('stops asking once you go to all work without asking to see them', async () => {
		const { container } = await visitClosedWork();
		at('/works');
		await settle();
		await vi.advanceTimersByTimeAsync(30_000);
		expect(lastUrl()).toMatch(/\/works$/);
		expect(container.querySelector('[data-testid="closed"]')?.textContent).toBe('false');
	});

	it('stops asking once an open Work is opened', async () => {
		await visitClosedWork();
		at('/works/ENG-100', { key: 'ENG-100' });
		await settle();
		await vi.advanceTimersByTimeAsync(30_000);
		expect(lastUrl()).toMatch(/\/works$/);
	});
});
