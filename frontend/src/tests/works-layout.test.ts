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
	const open = () => render(Harness, { props: { data: { works: Promise.resolve(answer()) } } });

	it('goes up from a Work to all work, with the plain call', () => {
		at('/works/ENG-100', { key: 'ENG-100' });
		open();
		esc();
		expect(goto).toHaveBeenCalledTimes(1);
		expect(goto).toHaveBeenCalledWith('/works');
	});

	it('closes a repo panel without moving the window, like the Back link', () => {
		at('/works/ENG-100/infra', { key: 'ENG-100', repo: 'infra' });
		open();
		esc();
		expect(goto).toHaveBeenCalledTimes(1);
		expect(goto).toHaveBeenCalledWith('/works/ENG-100', { noScroll: true });
	});

	it('closes a ticket panel without moving the window', () => {
		at('/works/ENG-100/infra/ENG-104', { key: 'ENG-100', repo: 'infra', ticket: 'ENG-104' });
		open();
		esc();
		expect(goto).toHaveBeenCalledTimes(1);
		expect(goto).toHaveBeenCalledWith('/works/ENG-100/infra', { noScroll: true });
	});

	it('ignores a trailing slash when it decides', () => {
		at('/works/ENG-100/infra/', { key: 'ENG-100', repo: 'infra' });
		open();
		esc();
		expect(goto).toHaveBeenCalledWith('/works/ENG-100', { noScroll: true });
	});

	it('does nothing on the top layer', () => {
		open();
		esc();
		expect(goto).not.toHaveBeenCalled();
	});

	it('ignores other keys and keys already handled', () => {
		at('/works/ENG-100', { key: 'ENG-100' });
		open();
		esc({ key: 'Enter' });
		const handled = new KeyboardEvent('keydown', { key: 'Escape', cancelable: true });
		handled.preventDefault();
		window.dispatchEvent(handled);
		expect(goto).not.toHaveBeenCalled();
	});

	it('leaves Esc to a field being typed in', () => {
		at('/works/ENG-100', { key: 'ENG-100' });
		const { container } = open();
		const input = document.createElement('input');
		container.append(input);
		input.focus();
		esc();
		expect(goto).not.toHaveBeenCalled();
	});

	it('leaves Esc to the command palette', () => {
		at('/works/ENG-100', { key: 'ENG-100' });
		open();
		commandPalette.open();
		esc();
		expect(goto).not.toHaveBeenCalled();
	});

	it.each(['dialog', 'alertdialog'])('leaves Esc to an open %s', (role) => {
		at('/works/ENG-100', { key: 'ENG-100' });
		open();
		const box = document.createElement('div');
		box.setAttribute('role', role);
		document.body.append(box);
		esc();
		expect(goto).not.toHaveBeenCalled();
	});

	it('stops listening once the layout is gone', () => {
		at('/works/ENG-100', { key: 'ENG-100' });
		const { unmount } = open();
		unmount();
		esc();
		expect(goto).not.toHaveBeenCalled();
	});

	it('runs after a handler that was added earlier and marks Esc handled', () => {
		const earlier = (e: KeyboardEvent) => e.preventDefault();
		window.addEventListener('keydown', earlier);
		at('/works/ENG-100', { key: 'ENG-100' });
		open();
		esc();
		window.removeEventListener('keydown', earlier);
		expect(goto).not.toHaveBeenCalled();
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

	it('asks with refresh=true, and loads closed Works once, which later polls keep', async () => {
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

	it('keeps closed Works from an earlier visit on screen and asks for them again', async () => {
		env.browser = true;
		keepAnswer(answer({ works: [WORK, { ...WORK, key: 'ENG-400', closed: '2026-12-01' }] }));
		const { container } = render(Harness, {
			props: { data: { works: Promise.resolve(answer()) } }
		});
		await settle();
		expect(fetchMock.mock.calls[0][0]).toMatch(/\/works\?all=true$/);
		expect(text(container, 'closed')).toBe('true');
	});
});
