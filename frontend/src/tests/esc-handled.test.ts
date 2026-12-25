import { describe, it, expect, vi, beforeAll, afterEach } from 'vitest';
import { render, cleanup, fireEvent } from '@testing-library/svelte';
import { tick } from 'svelte';
import Header from '$lib/components/Header.svelte';
import LiveSessionsDock from '$lib/components/LiveSessionsDock.svelte';

vi.mock('$app/navigation', () => ({ afterNavigate: vi.fn(), goto: vi.fn() }));
vi.mock('$app/stores', async () => {
	const { readable } = await import('svelte/store');
	return { page: readable({ url: new URL('http://localhost/works'), params: {} }) };
});
vi.mock('$lib/stores/liveSessionsFeed', async () => {
	const { readable } = await import('svelte/store');
	const session = {
		session_id: 'a1',
		slug: 'quiet-river',
		status: 'active',
		transcript_exists: true,
		cwd: '/home/dev/demo',
		project_slug: 'demo',
		project_encoded_name: '-demo'
	};
	return {
		liveSessionsFeed: { ...readable([session]), start: vi.fn(), stop: vi.fn() }
	};
});

function esc() {
	const event = new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true });
	window.dispatchEvent(event);
	return event;
}

// jsdom has no Web Animations, which the dock's transitions call
beforeAll(() => {
	Element.prototype.animate = vi.fn(() => ({
		cancel: vi.fn(),
		finish: vi.fn(),
		finished: Promise.resolve(),
		currentTime: 0,
		onfinish: null
	})) as never;
});

afterEach(cleanup);

describe('Esc that closes something is marked handled', () => {
	it('Header: the mobile menu', async () => {
		const { getByLabelText } = render(Header);
		expect(esc().defaultPrevented).toBe(false);
		await fireEvent.click(getByLabelText('Toggle menu'));
		expect(esc().defaultPrevented).toBe(true);
		await tick();
		expect(esc().defaultPrevented).toBe(false);
	});

	it('Dock: the open panel', async () => {
		const { container } = render(LiveSessionsDock);
		const pill = container.querySelector<HTMLButtonElement>('.dock-pill');
		expect(pill).not.toBeNull();
		expect(esc().defaultPrevented).toBe(false);
		await fireEvent.click(pill!);
		expect(pill!.getAttribute('aria-expanded')).toBe('true');
		expect(esc().defaultPrevented).toBe(true);
		await tick();
		expect(pill!.getAttribute('aria-expanded')).toBe('false');
		expect(esc().defaultPrevented).toBe(false);
	});
});
