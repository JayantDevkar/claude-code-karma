import { describe, it, expect } from 'vitest';
import type { Work, WorkStepRec } from '$lib/api-types';
import { mapLayout } from '$lib/utils/works-map';
import {
	FULL,
	COMPACT,
	mapGeometry,
	samplePath,
	type Box,
	type Point
} from '$lib/utils/works-map-geometry';
import { WORK } from './fixtures/works-command-center';

const inside = ([x, y]: Point, b: Box) => x > b.x && x < b.x + b.w && y > b.y && y < b.y + b.h;
const overlap = (a: Box, b: Box) =>
	a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

const geometry = (work: Work, size = FULL) => mapGeometry(work, mapLayout(work)!, size);

/** alpha feeds beta and gamma, beta feeds gamma: three columns on one row */
function chain(handoff = false): Work {
	const base = WORK.steps.find((s) => s.id === 's2')!;
	const steps: WorkStepRec[] = handoff
		? [{ ...base, id: 'h1', repo: 'alpha', to_repo: 'gamma', ticket: '' }]
		: [];
	return {
		...WORK,
		tickets: [],
		peers: [],
		steps,
		parts: [
			{
				repo: 'alpha',
				part: 'Reads',
				feeds: [
					{ repo: 'beta', label: 'rows' },
					{ repo: 'gamma', label: 'the schema' }
				]
			},
			{ repo: 'beta', part: 'Sorts', feeds: [{ repo: 'gamma', label: 'sorted rows' }] },
			{ repo: 'gamma', part: 'Writes', feeds: [] }
		]
	};
}

/** north feeds sink and hands off to it; south, a row below, feeds three repos */
function fanOut(): Work {
	const base = WORK.steps.find((s) => s.id === 's2')!;
	return {
		...WORK,
		tickets: [],
		peers: [],
		steps: [{ ...base, id: 'h1', repo: 'north', to_repo: 'sink', ticket: '' }],
		parts: [
			{ repo: 'north', part: 'Finds', feeds: [{ repo: 'sink', label: 'row files' }] },
			{
				repo: 'south',
				part: 'Refills',
				feeds: [
					{ repo: 'sink', label: 'late-data file' },
					{ repo: 'relay', label: 'refill messages' },
					{ repo: 'store', label: 'functions and queues' }
				]
			},
			{ repo: 'sink', part: 'Counts', feeds: [] },
			{ repo: 'relay', part: 'Sends', feeds: [] },
			{ repo: 'store', part: 'Keeps', feeds: [] }
		]
	};
}

describe('map geometry: arrows', () => {
	it('draws two feeds between one pair as one arrow', () => {
		const work = {
			...WORK,
			parts: WORK.parts.map((p) =>
				p.repo === 'collector'
					? {
							...p,
							feeds: [
								{ repo: 'exporter', label: 'row files' },
								{ repo: 'exporter', label: 'row counts' }
							]
						}
					: p
			)
		};
		expect(geometry(work).flows.filter((f) => f.from === 'collector')).toHaveLength(1);
	});

	it('draws no labels on the lines, at either size', () => {
		for (const size of [FULL, COMPACT]) {
			const g = geometry(WORK, size);
			expect(g.flows).toHaveLength(3);
			for (const f of g.flows) {
				expect(Object.keys(f).sort()).toEqual(['d', 'from', 'head', 'path', 'to']);
			}
		}
	});

	it('gives a full node room for its feeds', () => {
		expect([FULL.w, FULL.h, FULL.colGap, FULL.rowGap]).toEqual([210, 136, 93, 40]);
		expect([COMPACT.w, COMPACT.h, COMPACT.colGap]).toEqual([132, 56, 24]);
	});

	it('keeps every line and number out of every node when a lower repo fans out', () => {
		for (const size of [FULL, COMPACT]) {
			const g = geometry(fanOut(), size);
			const nodes = [...g.nodes.values()];
			expect(g.flows).toHaveLength(4);
			for (const line of [...g.flows, ...g.routes]) {
				const points = samplePath(line.path, 24);
				expect(points.length).toBeGreaterThanOrEqual(24);
				for (const p of points) for (const n of nodes) expect(inside(p, n)).toBe(false);
			}
			for (const { mark } of g.routes) {
				const circle = {
					x: mark[0] - size.r,
					y: mark[1] - size.r,
					w: 2 * size.r,
					h: 2 * size.r
				};
				for (const n of nodes) expect(overlap(circle, n)).toBe(false);
				expect(mark[0]).toBeGreaterThan(0);
				expect(mark[0]).toBeLessThan(g.width);
				expect(mark[1]).toBeGreaterThan(0);
				expect(mark[1]).toBeLessThan(g.height);
			}
		}
	});
});

/** hub hands off twice: to left and right, one row apart in the next column, or twice to left */
function handsOff(targets: string[]): Work {
	const base = WORK.steps.find((s) => s.id === 's2')!;
	return {
		...WORK,
		tickets: [],
		peers: [],
		steps: targets.map((to, i) => ({
			...base,
			id: `h${i}`,
			repo: 'hub',
			to_repo: to,
			ticket: ''
		})),
		parts: [
			{
				repo: 'hub',
				part: 'Sends',
				feeds: [
					{ repo: 'left', label: 'rows' },
					{ repo: 'right', label: 'counts' }
				]
			},
			{ repo: 'left', part: 'Reads', feeds: [] },
			{ repo: 'right', part: 'Counts', feeds: [] }
		]
	};
}

/** top, middle and bottom, one column, all feed sink */
function fanIn(): Work {
	return {
		...WORK,
		tickets: [],
		peers: [],
		steps: [],
		parts: [
			{ repo: 'top', part: '', feeds: [{ repo: 'sink', label: '' }] },
			{ repo: 'middle', part: '', feeds: [{ repo: 'sink', label: '' }] },
			{ repo: 'bottom', part: '', feeds: [{ repo: 'sink', label: '' }] },
			{ repo: 'sink', part: '', feeds: [] }
		]
	};
}

const apart = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const lastPoint = (path: { segments: { to: Point }[] }) =>
	path.segments[path.segments.length - 1].to;

describe('map geometry: hand-off numbers', () => {
	const spaced = (work: Work) => {
		for (const size of [FULL, COMPACT]) {
			const g = geometry(work, size);
			expect(g.routes).toHaveLength(2);
			const [a, b] = g.routes.map((r) => r.mark);
			expect(apart(a, b)).toBeGreaterThanOrEqual(2 * size.r + 4);
			for (const { mark } of g.routes) {
				const circle = {
					x: mark[0] - size.r,
					y: mark[1] - size.r,
					w: 2 * size.r,
					h: 2 * size.r
				};
				for (const n of g.nodes.values()) expect(overlap(circle, n)).toBe(false);
			}
		}
	};
	it('keeps apart the numbers of two hand-offs from one repo to two repos in the next column', () =>
		spaced(handsOff(['left', 'right'])));
	it('keeps apart the numbers of two hand-offs between one pair of repos', () =>
		spaced(handsOff(['left', 'left'])));
	it('keeps the numbers of three hand-offs from one repo apart at full size', () => {
		const g = geometry(handsOff(['left', 'right', 'left']));
		const marks = g.routes.map((r) => r.mark);
		for (let i = 0; i < marks.length; i++) {
			for (let j = i + 1; j < marks.length; j++) {
				expect(apart(marks[i], marks[j])).toBeGreaterThanOrEqual(2 * FULL.r + 4);
			}
		}
	});
});

describe('map geometry: arrows into one repo', () => {
	it('starts each arrow with a short straight run, 12 px at full size', () => {
		expect([FULL.run, COMPACT.run]).toEqual([12, 0]);
	});

	it('ends the arrows from three rows on three points of the target edge, in row order', () => {
		for (const size of [FULL, COMPACT]) {
			const g = geometry(fanIn(), size);
			const sink = g.nodes.get('sink')!;
			const ends = ['top', 'middle', 'bottom'].map((repo) =>
				lastPoint(g.flows.find((f) => f.from === repo)!.path)
			);
			for (const [x, y] of ends) {
				expect(x).toBe(sink.x - 1);
				expect(y).toBeGreaterThanOrEqual(sink.y + sink.h * 0.2);
				expect(y).toBeLessThanOrEqual(sink.y + sink.h * 0.8);
			}
			expect(ends[1][1] - ends[0][1]).toBeGreaterThanOrEqual(8);
			expect(ends[2][1] - ends[1][1]).toBeGreaterThanOrEqual(8);
		}
	});

	it('keeps the last third of those arrows apart from each other', () => {
		for (const size of [FULL, COMPACT]) {
			const g = geometry(fanIn(), size);
			const tails = g.flows.map((f) => {
				const points = samplePath(f.path, 24);
				return points.slice(Math.floor((points.length * 2) / 3));
			});
			for (let i = 0; i < tails.length; i++) {
				for (let j = i + 1; j < tails.length; j++) {
					for (const p of tails[i])
						for (const q of tails[j]) expect(apart(p, q)).toBeGreaterThan(3);
				}
			}
		}
	});

	it('still ends a single arrow at the middle of its target', () => {
		for (const size of [FULL, COMPACT]) {
			const g = geometry(chain(), size);
			const beta = g.nodes.get('beta')!;
			const into = g.flows.find((f) => f.to === 'beta')!;
			expect(lastPoint(into.path)[1]).toBe(beta.y + beta.h / 2);
		}
	});
});

describe('map geometry: lines that skip a column', () => {
	it('runs a feed that skips a column under the grid, never behind the repo between', () => {
		for (const size of [FULL, COMPACT]) {
			const g = geometry(chain(), size);
			const beta = g.nodes.get('beta')!;
			const skip = g.flows.find((f) => f.from === 'alpha' && f.to === 'gamma')!;
			for (const p of samplePath(skip.path, 24)) {
				for (const node of g.nodes.values()) expect(inside(p, node)).toBe(false);
			}
			expect(Math.max(...samplePath(skip.path, 24).map(([, y]) => y))).toBeGreaterThan(
				beta.y + beta.h
			);
		}
	});

	it('shows the number of a hand-off that skips a column, under the grid', () => {
		for (const size of [FULL, COMPACT]) {
			const g = geometry(chain(true), size);
			const [route] = g.routes;
			for (const node of g.nodes.values()) expect(inside(route.mark, node)).toBe(false);
			for (const p of samplePath(route.path, 24)) {
				for (const node of g.nodes.values()) expect(inside(p, node)).toBe(false);
			}
			const [x, y] = route.mark;
			expect(x - size.r).toBeGreaterThanOrEqual(0);
			expect(y + size.r).toBeLessThanOrEqual(g.height);
			expect(x + size.r).toBeLessThanOrEqual(g.width);
		}
	});

	it('gives each lane under the grid its own depth', () => {
		const g = geometry(chain(true));
		const lows = [...g.flows, ...g.routes]
			.map((l) => Math.max(...samplePath(l.path, 24).map(([, y]) => y)))
			.filter((y) => y > g.gridBottom);
		expect(lows).toHaveLength(2);
		expect(new Set(lows).size).toBe(2);
	});
});
