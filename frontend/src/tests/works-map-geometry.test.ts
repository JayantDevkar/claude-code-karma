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
