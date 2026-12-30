import { describe, it, expect, afterEach, beforeAll, beforeEach, vi } from 'vitest';
import { render, cleanup, fireEvent } from '@testing-library/svelte';
import type { TimelineEvent } from '$lib/api-types';
import ConversationTurns from '$lib/components/timeline/ConversationTurns.svelte';
import type { Place } from '$lib/components/timeline/conversation-turns';
import { ev, prompt, reply, tool } from './fixtures/turn-events';
import { layout, scrollingPage, VIEW, wait, world } from './fixtures/scrolling-page';

beforeAll(() => {
	globalThis.CSS ??= { escape: (s: string) => s } as unknown as typeof CSS;
});
beforeEach(scrollingPage);
afterEach(() => {
	cleanup();
	vi.restoreAllMocks();
	vi.unstubAllGlobals();
});

function mount(events: TimelineEvent[], start: Place | null = null, target?: HTMLElement) {
	const state = { place: start };
	const view = render(ConversationTurns, {
		...(target ? { target } : {}),
		props: {
			events,
			get place() {
				return state.place;
			},
			set place(value: Place | null) {
				state.place = value;
			}
		}
	});
	return { view, state };
}

// A hidden box has no height, and like the browser's observer this one reports only changes from 0
function resizeObserver() {
	const seen: { el: Element; cb: ResizeObserverCallback; height: number }[] = [];
	vi.stubGlobal(
		'ResizeObserver',
		class {
			constructor(private cb: ResizeObserverCallback) {}
			observe(el: Element) {
				seen.push({ el, cb: this.cb, height: 0 });
			}
			unobserve() {}
			disconnect() {}
		}
	);
	return function deliver() {
		for (const s of seen) {
			const height = s.el.closest('[hidden]') ? 0 : world.page;
			if (height === s.height) continue;
			s.height = height;
			s.cb([{ contentRect: { height } } as ResizeObserverEntry], {} as ResizeObserver);
		}
	};
}
const tab = () => {
	const panel = document.createElement('div');
	document.body.append(panel);
	return panel;
};
const five = () => 'abcde'.split('').flatMap((c) => [prompt(c), reply(c.toUpperCase())]);

describe('the place in a long conversation', () => {
	it('is kept at the end of a long newest answer, through a reload', async () => {
		layout([500, 6000]);
		const events = [prompt('a'), reply('A'), prompt('b'), reply('B')];
		const { state } = mount(events);
		await wait(400);
		await fireEvent.wheel(window);
		world.y = world.page - VIEW;
		await fireEvent.scroll(window);
		await wait(400);
		const left = world.y;
		cleanup();
		world.y = 0;
		mount(events, state.place);
		await wait(100);
		expect(world.y).toBe(left);
	});

	it('lands on the newest turn when the timeline arrived behind another tab', async () => {
		layout([500, 500, 500, 500, 2000]);
		const deliver = resizeObserver();
		const panel = tab();
		panel.hidden = true;
		mount(five(), null, panel);
		await wait(50);
		deliver();
		await fireEvent.pointerDown(window);
		panel.hidden = false;
		deliver();
		await wait(100);
		expect(world.y).toBe(world.tops[4] - 68);
		panel.remove();
	});
});

describe('a fold opened on a running turn', () => {
	it('keeps its steps where they are on a poll, and shows the current lists on reopening', async () => {
		const events = [prompt('a'), tool('Read', {}, 'r.ts'), tool('Bash', {}, 'ls')];
		const view = render(ConversationTurns, { props: { events, running: true } });
		const fold = view.getByRole('button', { name: /2 steps/ });
		await fireEvent.click(fold);
		const above = () => {
			const all = Array.from(
				view.container.querySelectorAll('.body > :not(.steps), .body li')
			);
			return all
				.slice(0, all.indexOf(view.container.querySelector('.steps li')!))
				.map((el) => el.textContent);
		};
		const before = above();
		await view.rerender({
			events: [
				...events,
				tool('Edit', { path: '/x/a.ts' }, 'a.ts'),
				tool('Bash', { result_status: 'error' }, 'npm test')
			],
			running: true
		});
		expect(above()).toEqual(before);
		expect(fold.textContent).toContain('1 file changed');
		expect(fold.textContent).toContain('1 command failed');
		await fireEvent.click(fold);
		await fireEvent.click(fold);
		expect(above().join()).toContain('Changed 1 file');
		expect(above().join()).toContain('1 command failed');
	});
});

describe('a notice once shown', () => {
	it('stays when a later reply marks the error healed, through the view switch', async () => {
		const asked = prompt('a');
		const said = reply('ONE');
		const error = ev('api_error', { healed: false }, 'limit');
		const shownNotices = new Set<string>();
		const props = { events: [asked, said, error], shownNotices };
		const view = render(ConversationTurns, { props });
		const notices = (c: HTMLElement) => c.querySelectorAll('[data-at]');
		expect(notices(view.container)).toHaveLength(1);
		const events = [
			asked,
			said,
			{ ...error, metadata: { healed: true } },
			prompt('go on'),
			reply('TWO')
		];
		await view.rerender({ events });
		expect(notices(view.container)).toHaveLength(1);
		expect(view.container.textContent).not.toContain('1 step');
		cleanup();
		const again = render(ConversationTurns, { props: { events, shownNotices } });
		expect(notices(again.container)).toHaveLength(1);
	});
});

describe('a running turn with several replies', () => {
	it('shows the same replies after a reload, so the saved offset means the same line', async () => {
		layout([2000]);
		const asked = prompt('a');
		const [one, two, three] = [reply('ONE'), reply('TWO'), reply('THREE')];
		const { view, state } = mount([asked, one]);
		await view.rerender({ events: [asked, one, two], running: true });
		await view.rerender({ events: [asked, one, two, three], running: true });
		await wait(100);
		await fireEvent.wheel(window);
		world.y = 600;
		await fireEvent.scroll(window);
		await wait(400);
		expect(view.container.querySelectorAll('.answer')).toHaveLength(3);
		expect(state.place?.from).toBe(one.id);
		cleanup();
		const again = mount([asked, one, two, three], state.place);
		expect(again.view.container.querySelectorAll('.answer')).toHaveLength(3);
	});
});

describe('the picker on a narrow page', () => {
	it('takes Tab into the chosen turn, only after a choice', async () => {
		const events = five();
		const { view } = mount(events);
		const picker = view.getByRole('combobox', { name: 'Prompt' });
		expect(await fireEvent.keyDown(picker, { key: 'Tab' })).toBe(true);
		await fireEvent.change(picker, { target: { value: events[4].id } });
		expect(await fireEvent.keyDown(picker, { key: 'Tab', shiftKey: true })).toBe(true);
		expect(await fireEvent.keyDown(picker, { key: 'Tab' })).toBe(false);
		expect(document.activeElement?.getAttribute('data-turn-id')).toBe(events[4].id);
	});
});

const pick = (view: ReturnType<typeof mount>['view'], id: string) =>
	fireEvent.change(view.getByRole('combobox', { name: 'Prompt' }), { target: { value: id } });
const read = (c: HTMLElement) => c.querySelector('[data-mark][aria-current="true"]')?.id;

describe('a jump', () => {
	it('holds its turn though the page cannot bring it to the top', async () => {
		layout([1000, 100, 100]);
		const events = 'abc'.split('').flatMap((c) => [prompt(c), reply(c.toUpperCase())]);
		const { view } = mount(events);
		await wait(100);
		await pick(view, events[2].id);
		await wait(100);
		expect(world.y).toBe(world.page - VIEW);
		expect(read(view.container)).toBe(`mark-${events[2].id}`);
	});

	it('is corrected when the turns above get their real height', async () => {
		layout([500, 500, 2000]);
		const events = 'abc'.split('').flatMap((c) => [prompt(c), reply(c.toUpperCase())]);
		const { view } = mount(events);
		await wait(100);
		await pick(view, events[2].id);
		layout([900, 500, 2000]);
		await wait(150);
		expect(world.tops[1] - world.y).toBe(68);
	});

	it('is let go as soon as the reader scrolls', async () => {
		layout([500, 500, 2000]);
		const events = 'abc'.split('').flatMap((c) => [prompt(c), reply(c.toUpperCase())]);
		const { view } = mount(events);
		await wait(100);
		await pick(view, events[2].id);
		await fireEvent.wheel(window);
		const left = world.y;
		layout([900, 500, 2000]);
		await wait(150);
		expect(world.y).toBe(left);
	});
});

describe('coming back from another tab', () => {
	it('returns to the line the reader was at', async () => {
		layout([500, 500, 500, 500, 2000]);
		const deliver = resizeObserver();
		const panel = tab();
		mount(five(), null, panel);
		deliver();
		await wait(100);
		await fireEvent.wheel(window);
		world.y = world.tops[1] + 100;
		await fireEvent.scroll(window);
		await wait(400);
		const left = world.y;
		panel.hidden = true;
		deliver();
		world.y = 0;
		panel.hidden = false;
		deliver();
		await wait(100);
		expect(world.y).toBe(left);
		panel.remove();
	});
});
