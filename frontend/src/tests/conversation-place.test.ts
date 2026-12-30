import { describe, it, expect, afterEach, beforeAll, beforeEach, vi } from 'vitest';
import { render, cleanup, fireEvent } from '@testing-library/svelte';
import type { TimelineEvent } from '$lib/api-types';
import ConversationTurns from '$lib/components/timeline/ConversationTurns.svelte';
import type { Place } from '$lib/components/timeline/conversation-turns';
import { prompt, reply } from './fixtures/turn-events';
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
