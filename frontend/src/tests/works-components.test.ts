import { describe, it, expect, afterEach } from 'vitest';
import { render, cleanup } from '@testing-library/svelte';
import ZoomBar from '$lib/components/works/ZoomBar.svelte';

afterEach(cleanup);

describe('ZoomBar', () => {
	it('marks layer 1 and links nothing', () => {
		const { container } = render(ZoomBar, { props: {} });
		expect(container.querySelector('[aria-current="page"]')?.textContent).toMatch(/All work/);
		expect(container.querySelectorAll('a')).toHaveLength(0);
	});
	it('links every layer above the current one', () => {
		const { container } = render(ZoomBar, {
			props: { workKey: 'ENG-100', repo: 'infra', ticket: 'ENG-104' }
		});
		expect([...container.querySelectorAll('a')].map((a) => a.getAttribute('href'))).toEqual([
			'/works',
			'/works/ENG-100',
			'/works/ENG-100/infra'
		]);
		expect(container.querySelector('[aria-current="page"]')?.textContent).toMatch(/ENG-104/);
	});
	it('draws the focus ring inside each link, where the scrolling bar cannot clip it', () => {
		const { container } = render(ZoomBar, {
			props: { workKey: 'ENG-100', repo: 'infra', ticket: 'ENG-104' }
		});
		const links = [...container.querySelectorAll('a')];
		expect(links).toHaveLength(3);
		for (const link of links) {
			expect(link.classList).toContain(
				'focus-visible:[box-shadow:inset_0_0_0_2px_var(--accent)]!'
			);
		}
	});
	it('encodes odd names', () => {
		const { container } = render(ZoomBar, { props: { workKey: 'A B', repo: 'x/y' } });
		expect(container.querySelectorAll('a')[1].getAttribute('href')).toBe('/works/A%20B');
	});
});
