import { describe, it, expect, afterEach, beforeAll, vi } from 'vitest';
import { render, cleanup, fireEvent } from '@testing-library/svelte';
import { tick } from 'svelte';
import PromptStrip from '$lib/components/timeline/PromptStrip.svelte';
import type { PromptRow } from '$lib/components/timeline/conversation-turns';

beforeAll(() => {
	globalThis.CSS ??= { escape: (s: string) => s } as unknown as typeof CSS;
});
afterEach(() => {
	cleanup();
	vi.useRealTimers();
	vi.restoreAllMocks();
});

const row = (id: string, extra: Partial<PromptRow> = {}): PromptRow => ({
	id,
	text: `prompt ${id}`,
	clock: '9:00 AM',
	day: 'Mon, Dec 28',
	files: 0,
	failed: 0,
	endedOnError: false,
	waiting: false,
	running: false,
	...extra
});
const rows = () => [row('a'), row('b', { failed: 2 }), row('c', { waiting: true })];
const marks = (c: HTMLElement) => Array.from(c.querySelectorAll<HTMLElement>('[data-mark]'));
const card = (c: HTMLElement) => c.querySelector<HTMLElement>('.card')!;

describe('the strip of prompts', () => {
	it('marks each prompt and says its state in words', () => {
		const { container } = render(PromptStrip, {
			props: { rows: rows(), readingId: 'c', onGo: vi.fn() }
		});
		expect(marks(container)).toHaveLength(3);
		expect(marks(container)[1].getAttribute('aria-label')).toContain('2 failed');
		expect(marks(container)[2].getAttribute('aria-label')).toContain('waiting on you');
		expect(marks(container)[2].getAttribute('aria-current')).toBe('true');
	});

	it('is red only for a turn that ended on an error, and says so in words', async () => {
		const some = [
			row('a', { failed: 2 }),
			row('b', { failed: 1, endedOnError: true }),
			row('c')
		];
		const { container, getByRole } = render(PromptStrip, {
			props: { rows: some, readingId: 'c', onGo: vi.fn() }
		});
		const red = marks(container).map((m) => m.classList.contains('failed'));
		expect(red).toEqual([false, true, false]);
		await fireEvent.keyDown(getByRole('listbox'), { key: 'Home' });
		expect(card(container).textContent).toContain('2 failed');
		expect(card(container).querySelector('.failed')).toBeNull();
		await fireEvent.keyDown(getByRole('listbox'), { key: 'ArrowDown' });
		expect(card(container).querySelector('.failed')?.textContent).toBe('Ended on an error');
	});

	it('looks with the arrows, goes with Enter and closes with Escape', async () => {
		const onGo = vi.fn();
		const view = render(PromptStrip, { props: { rows: rows(), readingId: 'c', onGo } });
		const strip = view.getByRole('listbox');
		await fireEvent.keyDown(strip, { key: 'Home' });
		expect(card(view.container).textContent).toContain('prompt a');
		expect(onGo).not.toHaveBeenCalled();
		await fireEvent.keyDown(strip, { key: 'ArrowDown' });
		// The strip's own scrolling must not move the look to where the pointer last was
		await fireEvent.scroll(strip);
		expect(card(view.container).textContent).toContain('2 failed');
		await fireEvent.keyDown(strip, { key: 'Enter' });
		expect(onGo).toHaveBeenCalledWith('b', false);
		await fireEvent.keyDown(strip, { key: 'Enter' });
		expect(onGo).toHaveBeenLastCalledWith('c', true);
		await fireEvent.keyDown(strip, { key: 'End' });
		await fireEvent.keyDown(strip, { key: 'Escape' });
		expect(card(view.container).className).not.toContain('show');
	});

	it('shows a card only after a moment, then follows the pointer', async () => {
		vi.useFakeTimers();
		const { container } = render(PromptStrip, {
			props: { rows: rows(), readingId: 'a', onGo: vi.fn() }
		});
		const strip = container.querySelector<HTMLElement>('.strip')!;
		const move = (y: number) =>
			fireEvent(strip, new MouseEvent('pointermove', { clientY: y, bubbles: true }));
		await move(20);
		expect(card(container).textContent).not.toContain('prompt');
		await vi.advanceTimersByTimeAsync(60);
		await tick();
		expect(card(container).textContent).toContain('prompt b');
		await move(40);
		expect(card(container).textContent).toContain('prompt c');
	});

	it('opens the list on a click, with day headings, and keeps it where it was scrolled', async () => {
		const view = render(PromptStrip, {
			props: { rows: rows(), readingId: 'c', onGo: vi.fn() }
		});
		expect(view.container.querySelector('ol')).toBeNull();
		await fireEvent.click(view.getByRole('button', { name: 'All' }));
		const list = view.container.querySelector('ol')!;
		expect(list.textContent).toContain('Mon, Dec 28');
		list.scrollTop = 40;
		await view.rerender({ rows: [...rows(), row('d')] });
		expect(view.container.querySelector('ol')!.scrollTop).toBe(40);
		await fireEvent.keyDown(window, { key: 'Escape' });
		expect(view.container.querySelector('ol')).toBeNull();
	});

	it('leaves a hand-scrolled strip alone on a poll', async () => {
		vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (
			this: HTMLElement
		) {
			return (
				this.dataset.mark ? { top: 200, bottom: 214 } : { top: 0, bottom: 100 }
			) as DOMRect;
		});
		const view = render(PromptStrip, {
			props: { rows: rows(), readingId: 'c', onGo: vi.fn() }
		});
		const strip = view.container.querySelector<HTMLElement>('.strip')!;
		await tick();
		expect(strip.scrollTop).toBeGreaterThan(0);
		strip.scrollTop = 0;
		await view.rerender({ rows: [...rows(), row('d')], readingId: 'c' });
		await tick();
		expect(strip.scrollTop).toBe(0);
		await view.rerender({ readingId: 'a' });
		await tick();
		expect(strip.scrollTop).toBeGreaterThan(0);
	});

	it('goes to the current mark once its tab is shown, when it was built hidden', async () => {
		let hidden = true;
		let resized = () => {};
		vi.stubGlobal(
			'ResizeObserver',
			class {
				constructor(cb: () => void) {
					resized = cb;
				}
				observe() {}
				disconnect() {}
			}
		);
		vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (
			this: HTMLElement
		) {
			if (hidden) return { top: 0, bottom: 0 } as DOMRect;
			return (
				this.dataset.mark ? { top: 200, bottom: 216 } : { top: 0, bottom: 100 }
			) as DOMRect;
		});
		const view = render(PromptStrip, {
			props: { rows: rows(), readingId: 'c', onGo: vi.fn() }
		});
		const strip = view.container.querySelector<HTMLElement>('.strip')!;
		await tick();
		expect(strip.scrollTop).toBe(0);
		hidden = false;
		resized();
		await tick();
		await tick();
		expect(strip.scrollTop).toBeGreaterThan(0);
		vi.unstubAllGlobals();
	});

	it('follows the keys, not a pointer resting on the strip', async () => {
		const { container, getByRole } = render(PromptStrip, {
			props: { rows: rows(), readingId: 'a', onGo: vi.fn() }
		});
		const strip = getByRole('listbox');
		vi.spyOn(strip, 'matches').mockReturnValue(true);
		const move = (clientY: number) =>
			fireEvent(strip, new MouseEvent('pointermove', { clientY, bubbles: true }));
		await move(5);
		await fireEvent.keyDown(strip, { key: 'End' });
		// What a browser sends when the strip scrolls under the pointer
		await fireEvent.scroll(strip);
		await move(5);
		expect(card(container).textContent).toContain('prompt c');
		await move(22);
		expect(card(container).textContent).toContain('prompt b');
	});

	it('moves through the open list with the arrows, and keeps it where it opened', async () => {
		const view = render(PromptStrip, {
			props: { rows: rows(), readingId: 'b', onGo: vi.fn() }
		});
		await fireEvent.click(view.getByRole('button', { name: 'All' }));
		await tick();
		const at = () => (document.activeElement as HTMLElement).dataset.row;
		const key = (name: string) => fireEvent.keyDown(document.activeElement!, { key: name });
		expect(at()).toBe('b');
		await key('ArrowDown');
		expect(at()).toBe('c');
		await key('Home');
		expect(at()).toBe('a');
		const list = view.container.querySelector('ol')!;
		const strip = view.getByRole('listbox');
		Object.defineProperty(strip, 'scrollHeight', { value: 900 });
		await view.rerender({ rows: [...rows(), row('d')] });
		await tick();
		await tick();
		expect(strip.className).toContain('over');
		expect(list.className).not.toContain('up');
	});
});
