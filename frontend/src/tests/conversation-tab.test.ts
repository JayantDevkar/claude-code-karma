import { describe, it, expect, afterEach, beforeAll, beforeEach, vi } from 'vitest';
import { render, cleanup, fireEvent, waitFor } from '@testing-library/svelte';
import type { LiveSessionSummary, SessionDetail } from '$lib/api-types';
import { installMemoryStorage, MemoryStorage } from './fixtures/memory-storage';
import { prompt, reply, tool } from './fixtures/turn-events';
import { layout, scrollingPage, VIEW, wait, world } from './fixtures/scrolling-page';

const replaceState = vi.hoisted(() => vi.fn());
vi.mock('$app/navigation', () => ({ replaceState, goto: vi.fn() }));
vi.mock('$app/environment', () => ({ browser: true }));

const { default: ConversationView } =
	await import('$lib/components/conversation/ConversationView.svelte');
const { keyboardOverrides } = await import('$lib/stores/keyboardOverrides');
const { clearTabResourceCache } = await import('$lib/components/conversation/tabData');

const UUID = 'abcdef12-0000-0000-0000-000000000000';
const PATH = '/projects/-x-ferry/ferry';
const events = 'abc'
	.split('')
	.flatMap((c) => [prompt(c), reply(c.toUpperCase())])
	.concat(prompt('push'), tool('Bash', { has_result: undefined }, 'git push'));
const entity = {
	uuid: UUID,
	slug: 'ferry',
	session_titles: [],
	models_used: [],
	git_branches: [],
	message_count: 8,
	start_time: '2026-12-29T09:00:00Z',
	subagent_count: 0,
	tools_used: []
} as unknown as SessionDetail;

// What the live-session poll answers; null when the session was never tracked
let live: Partial<LiveSessionSummary> | null = null;

beforeAll(() => {
	globalThis.CSS ??= { escape: (s: string) => s } as unknown as typeof CSS;
});
beforeEach(() => {
	scrollingPage();
	// jsdom has none; the Event log follows its newest event with it
	Element.prototype.scrollIntoView = vi.fn();
	layout([500, 500, 500, 2000]);
	live = null;
	installMemoryStorage();
	vi.stubGlobal('sessionStorage', new MemoryStorage());
	vi.stubGlobal('matchMedia', () => Object.assign(new EventTarget(), { matches: true }));
	vi.stubGlobal(
		'fetch',
		vi.fn(async (url: string) => {
			const data = url.includes('/live-sessions/')
				? live
				: url.includes('/timeline')
					? events
					: /\/sessions\/[^/?]+(\?|$)/.test(url)
						? entity
						: [];
			return { ok: !!data, status: data ? 200 : 404, json: async () => data };
		})
	);
});
afterEach(() => {
	cleanup();
	clearTabResourceCache();
	replaceState.mockClear();
	vi.restoreAllMocks();
	vi.unstubAllGlobals();
});

async function open(query: string, session = entity, sessionUuid?: string) {
	window.history.replaceState(null, '', `${PATH}${query}`);
	const view = render(ConversationView, {
		props: { entity: session, encodedName: '-x-ferry', sessionSlug: 'ferry', sessionUuid }
	});
	if (query.includes('tab=timeline') && !query.includes('view=log')) {
		await waitFor(() => expect(view.container.querySelector('[data-turn-id]')).toBeTruthy());
		await wait(100);
	}
	return view;
}
const find = () => fireEvent.keyDown(window, { key: 'f', metaKey: true });
const url = () => new URL(replaceState.mock.lastCall![0]);

describe('the session page around the conversation', () => {
	it('leaves Cmd+F to the browser in the Conversation view only', async () => {
		await open('?tab=timeline');
		expect(await find()).toBe(true);
		cleanup();
		await open('?tab=timeline&view=log');
		expect(await find()).toBe(false);
		cleanup();
		await open('');
		expect(await find()).toBe(false);
	});

	it('has the Event log as a tab of its own, and opens it from the old link too', async () => {
		const view = await open('?tab=timeline');
		const tab = (name: RegExp) => view.getByRole('tab', { name });
		expect(tab(/Conversation/).getAttribute('aria-selected')).toBe('true');
		expect(tab(/Event log/).getAttribute('aria-selected')).toBe('false');
		expect(view.queryByRole('radiogroup')).toBeNull();
		expect(document.body.textContent).not.toContain('Each prompt, the work it took');
		cleanup();
		for (const link of ['?tab=log', '?tab=timeline&view=log']) {
			const log = await open(link);
			const opened = log.getByRole('tab', { name: /Event log/ });
			await waitFor(() => expect(opened.getAttribute('aria-selected')).toBe('true'));
			await waitFor(() => expect(url().searchParams.get('tab')).toBe('log'));
			expect(url().searchParams.get('view')).toBeNull();
			cleanup();
		}
	});

	it('keeps the search of the Event log, and the place in the conversation, across tabs', async () => {
		const view = await open(`?tab=timeline&turn=${events[2].id}`);
		const go = async (name: RegExp) => {
			await fireEvent.focus(view.getByRole('tab', { name }));
			await wait(50);
		};
		await go(/Event log/);
		expect(url().searchParams.get('tab')).toBe('log');
		expect(url().searchParams.get('turn')).toBe(events[2].id);
		const box = () => view.getByPlaceholderText(/Search events/) as HTMLInputElement;
		await fireEvent.input(box(), { target: { value: 'push' } });
		await go(/Overview/);
		await go(/Event log/);
		expect(box().value).toBe('push');
	});

	it('gives Cmd+K back to the command menu when the Event log is left', async () => {
		const view = await open('?tab=timeline');
		const go = async (name: RegExp) => {
			await fireEvent.focus(view.getByRole('tab', { name }));
			await wait(50);
		};
		expect(keyboardOverrides.getCtrlKOverride()).toBeNull();
		await go(/Event log/);
		expect(keyboardOverrides.getCtrlKOverride()).not.toBeNull();
		await go(/Conversation/);
		expect(keyboardOverrides.getCtrlKOverride()).toBeNull();
		await go(/Event log/);
		expect(keyboardOverrides.getCtrlKOverride()).not.toBeNull();
	});

	it('gives the Event log no new events while another tab is open', async () => {
		live = { status: 'active', session_id: UUID };
		localStorage.setItem('claude-code-karma-tail-events', 'false');
		const view = await open('?tab=log');
		const cards = () => view.container.querySelectorAll('[data-event-index]').length;
		await waitFor(() => expect(cards()).toBe(events.length));
		await fireEvent.focus(view.getByRole('tab', { name: /Conversation/ }));
		const turns = () => view.container.querySelectorAll('[data-turn-id]').length;
		await waitFor(() => expect(turns()).toBe(4));
		const before = events.length;
		events.push(prompt('late'));
		try {
			await waitFor(() => expect(turns()).toBe(5), { timeout: 5000 });
			expect(cards()).toBe(before);
			await fireEvent.focus(view.getByRole('tab', { name: /Event log/ }));
			await waitFor(() => expect(cards()).toBe(before + 1));
		} finally {
			events.pop();
		}
	});

	it('starts another tab at its top when the bar is pinned, and leaves it alone when not', async () => {
		const view = await open('?tab=timeline');
		const root = view.container.querySelector<HTMLElement>('[data-tab-bar]')!.parentElement!;
		const scroll = vi.fn();
		window.scrollBy = scroll as unknown as typeof window.scrollBy;
		const at = (top: number) => (root.getBoundingClientRect = () => ({ top }) as DOMRect);
		at(-900);
		await fireEvent.focus(view.getByRole('tab', { name: /Overview/ }));
		await wait(20);
		expect(scroll).toHaveBeenLastCalledWith({ top: -956, behavior: 'instant' });
		await fireEvent.focus(view.getByRole('tab', { name: /Conversation/ }));
		await wait(100);
		scroll.mockClear();
		at(300);
		await fireEvent.focus(view.getByRole('tab', { name: /Overview/ }));
		await wait(20);
		expect(scroll).not.toHaveBeenCalled();
	});

	it('says that a subagent works only while its parent lists it as running', async () => {
		const agent = {
			...entity,
			agent_id: 'a1',
			is_subagent: true,
			context: 'subagent',
			parent_session_uuid: UUID
		} as unknown as SessionDetail;
		const WORKING = 'Claude is working…';
		live = { status: 'active', session_id: UUID, subagents: {} };
		await open('?tab=timeline', agent, UUID);
		await wait(50);
		expect(document.body.textContent).not.toContain(WORKING);
		cleanup();
		clearTabResourceCache();
		live.subagents = { a1: { agent_id: 'a1', status: 'running' } } as never;
		await open('?tab=timeline', agent, UUID);
		await waitFor(() => expect(document.body.textContent).toContain(WORKING));
	});

	it('keeps Files in the bar only when the session touched a file', async () => {
		const files = async (tools_used: Record<string, number>) => {
			const view = await open('', { ...entity, tools_used } as unknown as SessionDetail);
			const found = view.queryByRole('tab', { name: /Files/ });
			cleanup();
			return !!found;
		};
		expect(await files({ Bash: 4, Glob: 2 })).toBe(false);
		expect(await files({ Bash: 4, Edit: 1 })).toBe(true);
	});

	it('opens at the turn the URL names, at the line this tab kept', async () => {
		await open(`?tab=timeline&turn=${events[2].id}`);
		expect(world.y).toBe(world.tops[1] - 68);
		cleanup();
		sessionStorage.setItem(
			`karma:turn:${PATH}`,
			JSON.stringify({ id: events[2].id, offset: 90 })
		);
		world.y = 0;
		await open(`?tab=timeline&turn=${events[2].id}`);
		expect(world.y).toBe(world.tops[1] - 68 + 90);
	});

	it('writes the turn to the URL once scrolling settles', async () => {
		await open('?tab=timeline');
		await wait(300);
		replaceState.mockClear();
		await fireEvent.wheel(window);
		world.y = world.tops[1] - 68 + 90;
		await fireEvent.scroll(window);
		await wait(50);
		expect(replaceState).not.toHaveBeenCalled();
		await wait(350);
		expect(url().searchParams.get('turn')).toBe(events[2].id);
		expect(JSON.parse(sessionStorage.getItem(`karma:turn:${PATH}`)!).offset).toBe(90);
	});
});

describe('Tail Events', () => {
	const button = async () => {
		live = { status: 'active', session_id: UUID };
		const view = await open('?tab=timeline&view=log');
		const found = await view.findByRole('button', { name: 'Tail Events' });
		await wait(20);
		return found;
	};
	const KEY = 'claude-code-karma-tail-events';

	it('starts on, and stores nothing until the button is used', async () => {
		expect((await button()).getAttribute('aria-pressed')).toBe('true');
		expect(localStorage.getItem(KEY)).toBeNull();
	});

	it('stays off in the next session once turned off, and on again once turned on', async () => {
		for (const pressed of ['false', 'true']) {
			await fireEvent.click(await button());
			cleanup();
			clearTabResourceCache();
			expect((await button()).getAttribute('aria-pressed')).toBe(pressed);
			cleanup();
			clearTabResourceCache();
		}
	});

	it('says that Claude is working whether tailing is on or off, until it stops', async () => {
		await fireEvent.click(await button());
		// The hidden Conversation panel says it too
		const log = () =>
			document.querySelector('[role="tabpanel"][aria-label="Event log"]')?.textContent ?? '';
		// Beside the button, and where the log ends for now
		expect(log().split('Claude is working…')).toHaveLength(3);
		expect(log()).not.toContain('End of timeline');
		cleanup();
		clearTabResourceCache();
		live = { status: 'stopped', session_id: UUID };
		const view = await open('?tab=timeline&view=log');
		await view.findByRole('button', { name: 'Tail Events' });
		expect(log()).not.toContain('Claude is working…');
		expect(log()).toContain('End of timeline');
	});

	it('counts a quiet turn as working, but not one that was interrupted', async () => {
		live = { status: 'idle', session_id: UUID };
		const working = () => waitFor(() => expect(document.body.textContent).toContain(WORKING));
		const WORKING = 'Claude is working…';
		await open('?tab=timeline');
		await working();
		cleanup();
		clearTabResourceCache();
		const stop = { ...reply('stop'), event_type: 'system_notice' as const };
		events.push({ ...stop, metadata: { kind: 'interrupted' } });
		try {
			await open('?tab=timeline');
			await wait(50);
			expect(document.body.textContent).not.toContain(WORKING);
		} finally {
			events.pop();
		}
	});

	it('keeps the way to the whole log when the session ends while tailing', async () => {
		const tail = await button();
		live = { status: 'ended', session_id: UUID };
		await waitFor(() => expect(document.body.textContent).toContain('End of timeline'), {
			timeout: 3000
		});
		expect(tail.isConnected).toBe(true);
		expect(document.body.textContent).toContain(`Last 3 of ${events.length} events`);
		await fireEvent.click(tail);
		expect(document.body.textContent).not.toContain('Last 3 of');
	});

	it('still works where the browser blocks storage', async () => {
		const blocked = (key: string) => {
			if (key === KEY) throw new Error('blocked');
			return null;
		};
		vi.stubGlobal('localStorage', { getItem: blocked, setItem: blocked });
		const tail = await button();
		expect(tail.getAttribute('aria-pressed')).toBe('true');
		await fireEvent.click(tail);
		expect(tail.getAttribute('aria-pressed')).toBe('false');
	});
});
