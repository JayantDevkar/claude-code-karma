import { vi } from 'vitest';

export const VIEW = 800;
/** A page that really scrolls: turn tops follow scrollY and scrollBy stops at both ends. */
export const world = { y: 0, tops: [] as number[], heights: [] as number[], page: 0 };
export const wait = (ms = 0) => new Promise((r) => setTimeout(r, ms));

export function layout(heights: number[], from = 200) {
	world.heights = heights;
	world.tops = [];
	let y = from;
	for (const h of heights) {
		world.tops.push(y);
		y += h + 36;
	}
	world.page = y + 60;
}

/** Call before each test; vi.restoreAllMocks() undoes the spies. */
export function scrollingPage() {
	world.y = 0;
	Object.defineProperty(window, 'innerHeight', { value: VIEW, configurable: true });
	vi.spyOn(window, 'scrollY', 'get').mockImplementation(() => world.y);
	vi.spyOn(document.documentElement, 'scrollHeight', 'get').mockImplementation(() => world.page);
	window.scrollBy = ((o: { top: number }) => {
		world.y = Math.max(0, Math.min(world.page - VIEW, world.y + o.top));
		window.dispatchEvent(new Event('scroll'));
	}) as unknown as typeof window.scrollBy;
	vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (
		this: HTMLElement
	) {
		const i = Array.from(document.querySelectorAll('[data-turn-id]')).indexOf(this);
		if (i < 0) return { top: 0, bottom: 0, height: 0 } as DOMRect;
		const top = world.tops[i] - world.y;
		return { top, bottom: top + world.heights[i], height: world.heights[i] } as DOMRect;
	});
}
