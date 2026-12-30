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
});
