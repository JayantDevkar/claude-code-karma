import { describe, expect, it } from 'vitest';
import { mapLayout, type MapLayout } from '$lib/utils/works-map';
import { WORK, unrecorded } from './fixtures/works-command-center';

const part = (repo: string, feeds: string[]) => ({
	repo,
	part: '',
	feeds: feeds.map((r) => ({ repo: r, label: '' }))
});
const bare = (parts: ReturnType<typeof part>[]) => ({
	...unrecorded(),
	peers: [],
	tickets: [],
	parts
});
const cols = (m: MapLayout) => Object.fromEntries(m.nodes.map((n) => [n.repo, n.col]));

describe('mapLayout', () => {
	it('puts each repo one column after the repos that feed it', () => {
		const m = mapLayout(WORK)!;
		expect(m.nodes).toEqual([
			{ repo: 'collector', col: 0, row: 0 },
			{ repo: 'scheduler', col: 0, row: 1 },
			{ repo: 'infra', col: 0, row: 2 },
			{ repo: 'exporter', col: 1, row: 0 }
		]);
		expect([m.cols, m.rows]).toEqual([2, 3]);
		expect(m.flows).toContainEqual({ from: 'collector', to: 'exporter', label: 'row files' });
	});

	it('chains', () => {
		expect(cols(mapLayout(bare([part('a', ['b']), part('b', ['c']), part('c', [])]))!)).toEqual(
			{ a: 0, b: 1, c: 2 }
		);
	});

	it('puts a repo that only feeds others right before the first repo it feeds', () => {
		const m = mapLayout(
			bare([part('a', ['b']), part('b', ['c']), part('c', []), part('x', ['c'])])
		)!;
		expect(cols(m)).toEqual({ a: 0, b: 1, c: 2, x: 1 });
	});

	it('routes each hand-off by where its two repos sit', () => {
		expect(mapLayout(WORK)!.routes).toEqual([
			{ n: 1, id: 's2', from: 'collector', to: 'exporter', shape: 'forward' },
			{ n: 2, id: 's3', from: 'infra', to: 'scheduler', shape: 'side' }
		]);
		const back = {
			...WORK,
			steps: WORK.steps.map((s) =>
				s.id === 's2' ? { ...s, repo: 'exporter', to_repo: 'collector' } : s
			)
		};
		expect(mapLayout(back)!.routes[0].shape).toBe('back');
	});

	it('is a plain list when nothing feeds anything, or repos feed each other in a circle', () => {
		expect(mapLayout(unrecorded())).toBeNull();
		expect(
			mapLayout({ ...WORK, parts: WORK.parts.map((p) => ({ ...p, feeds: [] })) })
		).toBeNull();
		expect(mapLayout(bare([part('a', ['b']), part('b', ['a'])]))).toBeNull();
	});

	it('ignores a feed to a repo that is not in the Work, and a hand-off that names no repo', () => {
		expect(mapLayout(bare([part('a', ['b', 'ghost']), part('b', [])]))!.flows).toHaveLength(1);
		const lost = {
			...WORK,
			steps: WORK.steps.map((s) => (s.id === 's3' ? { ...s, to_repo: '' } : s))
		};
		expect(mapLayout(lost)!.routes.map((r) => r.id)).toEqual(['s2']);
	});

	it('draws a repo that only a hand-off names, so its number has somewhere to go', () => {
		const named = {
			...WORK,
			steps: WORK.steps.map((s) => (s.id === 's3' ? { ...s, to_repo: 'billing' } : s))
		};
		const m = mapLayout(named)!;
		expect(m.nodes.map((n) => n.repo)).toContain('billing');
		expect(m.routes.map((r) => r.id)).toEqual(['s2', 's3']);
	});
});
