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

describe('map geometry: labels', () => {
	it('draws two feeds between one pair as one arrow with both labels joined', () => {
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
		const flows = geometry(work).flows.filter((f) => f.from === 'collector');
		expect(flows).toHaveLength(1);
		expect(flows[0].label).toBe('row files · row counts');
	});

	it('keeps every line of the fixture out of every label, and the labels apart, at full size', () => {
		const g = geometry(WORK);
		const boxes = g.flows.map((f) => f.box).filter((b): b is Box => b !== null);
		expect(boxes).toHaveLength(3);
		for (const line of [...g.flows, ...g.routes]) {
			const points = samplePath(line.path, 24);
			expect(points.length).toBeGreaterThanOrEqual(24);
			for (const p of points) for (const b of boxes) expect(inside(p, b)).toBe(false);
		}
		for (const [i, a] of boxes.entries()) {
			for (const b of boxes.slice(i + 1)) expect(overlap(a, b)).toBe(false);
		}
	});

	it('puts each label next to the node it leaves, inside the gap', () => {
		const g = geometry(WORK);
		for (const f of g.flows) {
			const from = g.nodes.get(f.from)!;
			expect(f.box!.x).toBeGreaterThan(from.x + from.w);
			expect(f.box!.x + f.box!.w).toBeLessThan(from.x + from.w + FULL.colGap);
			expect(f.box!.y + f.box!.h).toBeLessThan(from.y + from.h / 2);
		}
	});

	it('has no label boxes in compact size, and still one arrow per pair', () => {
		const g = geometry(WORK, COMPACT);
		expect(g.flows.every((f) => f.box === null)).toBe(true);
		expect(g.flows).toHaveLength(3);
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
