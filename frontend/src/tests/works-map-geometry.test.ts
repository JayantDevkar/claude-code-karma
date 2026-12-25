import { describe, it, expect } from 'vitest';
import type { Work, WorkStepRec } from '$lib/api-types';
import { boxPlan, ticketParts, type BoxPlan, type TicketParts } from '$lib/utils/works-chain';
import { mapLayout, type MapLayout, type MapRoute } from '$lib/utils/works-map';
import {
	FULL,
	COMPACT,
	WIDE,
	BOX_HEAD,
	REPO_LAST,
	REPO_MORE,
	REPO_NEXT,
	boxHeight,
	boxText,
	mapGeometry,
	mapSize,
	samplePath,
	ticketHeight,
	type Box,
	type Point
} from '$lib/utils/works-map-geometry';
import { WORK } from './fixtures/works-command-center';
import { KEPT, NOT_READ } from './fixtures/works-chain';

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

const TODAY_FULL = {
	nodes: new Map<string, Box>([
		['collector', { x: 28, y: 4, w: 210, h: 136 }],
		['scheduler', { x: 28, y: 180, w: 210, h: 136 }],
		['infra', { x: 28, y: 356, w: 210, h: 136 }],
		['exporter', { x: 331, y: 4, w: 210, h: 136 }]
	]),
	flows: [
		{
			from: 'collector',
			to: 'exporter',
			path: {
				start: [238, 72],
				segments: [{ to: [250, 72] }, { c1: [290, 72], c2: [290, 44.8], to: [330, 44.8] }]
			},
			d: 'M 238 72 L 250 72 C 290 72, 290 44.8, 330 44.8',
			head: 'M 323 40.8 L 330 44.8 L 323 48.8 Z'
		},
		{
			from: 'scheduler',
			to: 'exporter',
			path: {
				start: [238, 248],
				segments: [{ to: [250, 248] }, { c1: [290, 248], c2: [290, 72], to: [330, 72] }]
			},
			d: 'M 238 248 L 250 248 C 290 248, 290 72, 330 72',
			head: 'M 323 68 L 330 72 L 323 76 Z'
		},
		{
			from: 'infra',
			to: 'exporter',
			path: {
				start: [238, 424],
				segments: [
					{ to: [250, 424] },
					{ c1: [290, 424], c2: [290, 99.19999999999999], to: [330, 99.19999999999999] }
				]
			},
			d: 'M 238 424 L 250 424 C 290 424, 290 99.19999999999999, 330 99.19999999999999',
			head: 'M 323 95.19999999999999 L 330 99.19999999999999 L 323 103.19999999999999 Z'
		}
	],
	routes: [
		{
			n: 1,
			open: false,
			path: {
				start: [238, 86],
				segments: [{ to: [250, 86] }, { c1: [290.5, 86], c2: [290.5, 86], to: [331, 86] }]
			},
			d: 'M 238 86 L 250 86 C 290.5 86, 290.5 86, 331 86',
			mark: [284.0803222656251, 86.00000000000003]
		},
		{
			n: 2,
			open: true,
			path: { start: [28, 438], segments: [{ c1: [4, 438], c2: [4, 262], to: [28, 262] }] },
			d: 'M 28 438 C 4 438, 4 262, 28 262',
			mark: [10, 350]
		}
	],
	gridBottom: 492,
	width: 545,
	height: 496
};
const TODAY_COMPACT = {
	nodes: new Map<string, Box>([
		['collector', { x: 28, y: 4, w: 132, h: 56 }],
		['scheduler', { x: 28, y: 100, w: 132, h: 56 }],
		['infra', { x: 28, y: 196, w: 132, h: 56 }],
		['exporter', { x: 184, y: 4, w: 132, h: 56 }]
	]),
	flows: [
		{
			from: 'collector',
			to: 'exporter',
			path: {
				start: [160, 32],
				segments: [{ c1: [171.5, 32], c2: [171.5, 20.8], to: [183, 20.8] }]
			},
			d: 'M 160 32 C 171.5 32, 171.5 20.8, 183 20.8',
			head: 'M 176 16.8 L 183 20.8 L 176 24.8 Z'
		},
		{
			from: 'scheduler',
			to: 'exporter',
			path: {
				start: [160, 128],
				segments: [{ c1: [171.5, 128], c2: [171.5, 32], to: [183, 32] }]
			},
			d: 'M 160 128 C 171.5 128, 171.5 32, 183 32',
			head: 'M 176 28 L 183 32 L 176 36 Z'
		},
		{
			from: 'infra',
			to: 'exporter',
			path: {
				start: [160, 224],
				segments: [
					{
						c1: [171.5, 224],
						c2: [171.5, 43.199999999999996],
						to: [183, 43.199999999999996]
					}
				]
			},
			d: 'M 160 224 C 171.5 224, 171.5 43.199999999999996, 183 43.199999999999996',
			head: 'M 176 39.199999999999996 L 183 43.199999999999996 L 176 47.199999999999996 Z'
		}
	],
	routes: [
		{
			n: 1,
			open: false,
			path: { start: [160, 46], segments: [{ c1: [172, 46], c2: [172, 46], to: [184, 46] }] },
			d: 'M 160 46 C 172 46, 172 46, 184 46',
			mark: [172, 46]
		},
		{
			n: 2,
			open: true,
			path: {
				start: [28, 238],
				segments: [
					{ c1: [6.666666666666668, 238], c2: [6.666666666666668, 142], to: [28, 142] }
				]
			},
			d: 'M 28 238 C 6.666666666666668 238, 6.666666666666668 142, 28 142',
			mark: [12, 190]
		}
	],
	gridBottom: 252,
	width: 320,
	height: 256
};

describe("map geometry: today's output", () => {
	it('gives exactly the output it gave before heights, at both sizes', () => {
		expect(mapGeometry(WORK, mapLayout(WORK)!, FULL)).toEqual(TODAY_FULL);
		expect(mapGeometry(WORK, mapLayout(WORK)!, COMPACT)).toEqual(TODAY_COMPACT);
	});
});

/** alpha, beta and eps down column 0; gamma and delta down column 1; beta has no height of its own */
const HEIGHTS = new Map([
	['alpha', 200],
	['gamma', 100],
	['delta', 90],
	['eps', 60]
]);

function grid(
	flows: [string, string][] = [],
	routes: [string, string, MapRoute['shape']][] = []
): MapLayout {
	return {
		nodes: [
			{ repo: 'alpha', col: 0, row: 0 },
			{ repo: 'gamma', col: 1, row: 0 },
			{ repo: 'beta', col: 0, row: 1 },
			{ repo: 'delta', col: 1, row: 1 },
			{ repo: 'eps', col: 0, row: 2 }
		],
		flows: flows.map(([from, to]) => ({ from, to, label: '' })),
		routes: routes.map(([from, to, shape], i) => ({ n: i + 1, id: `r${i}`, from, to, shape })),
		cols: 2,
		rows: 3
	};
}

const sized = (layout: MapLayout) => mapGeometry({ ...WORK, steps: [] }, layout, FULL, HEIGHTS);

describe('map geometry: boxes of different heights', () => {
	it('a box takes its own height and its row takes the tallest', () => {
		const { nodes } = sized(grid());
		expect([...nodes].map(([repo, b]) => [repo, b.h])).toEqual([
			['alpha', 200],
			['gamma', 100],
			['beta', 136],
			['delta', 90],
			['eps', 60]
		]);
		expect(nodes.get('alpha')).toEqual({ x: 28, y: 4, w: 210, h: 200 });
		expect(nodes.get('gamma')).toEqual({ x: 331, y: 4, w: 210, h: 100 });
	});

	it('rows below a tall row start under it', () => {
		const { nodes } = sized(grid());
		// row 0 is 200 tall, row 1 is 136 (beta's default), with 40 between rows
		expect(nodes.get('beta')).toEqual({ x: 28, y: 244, w: 210, h: 136 });
		expect(nodes.get('delta')).toEqual({ x: 331, y: 244, w: 210, h: 90 });
		expect(nodes.get('eps')).toEqual({ x: 28, y: 420, w: 210, h: 60 });
	});

	it("an arrow leaves and enters at each box's own middle", () => {
		const { flows } = sized(
			grid([
				['alpha', 'delta'],
				['beta', 'gamma']
			])
		);
		const ends = flows.map((f) => [f.path.start, lastPoint(f.path)]);
		expect(ends).toEqual([
			[
				[238, 104],
				[330, 289]
			],
			[
				[238, 312],
				[330, 54]
			]
		]);
	});

	it("arrows into one box spread over the middle 60% of that box's height", () => {
		const { flows } = sized(
			grid([
				['alpha', 'gamma'],
				['beta', 'gamma'],
				['eps', 'gamma']
			])
		);
		expect(flows.map((f) => f.path.start)).toEqual([
			[238, 104],
			[238, 312],
			[238, 450]
		]);
		const ends = flows.map((f) => lastPoint(f.path));
		for (const [x] of ends) expect(x).toBe(330);
		[34, 54, 74].forEach((y, i) => expect(ends[i][1]).toBeCloseTo(y, 9));
	});

	it("a repeated hand-off's lanes fit the shorter of its two boxes", () => {
		const forward = (from: string, to: string, times: number) =>
			Array.from(
				{ length: times },
				() => [from, to, 'forward'] as [string, string, 'forward']
			);
		const { routes } = sized(
			grid([], [...forward('alpha', 'gamma', 6), ...forward('eps', 'gamma', 4)])
		);
		const ys = routes.map((r) => [r.path.start[1], lastPoint(r.path)[1]]);
		// alpha to gamma fits gamma's 100: 14, -14, 38, -38 below the middles, then round again
		expect(ys.slice(0, 6)).toEqual([
			[118, 68],
			[90, 40],
			[142, 92],
			[66, 16],
			[118, 68],
			[90, 40]
		]);
		// eps to gamma fits eps's 60: 14 and -14 only
		expect(ys.slice(6)).toEqual([
			[464, 68],
			[436, 40],
			[464, 68],
			[436, 40]
		]);
	});

	it("a side route runs between the two boxes' own middles", () => {
		const [route] = sized(grid([], [['alpha', 'eps', 'side']])).routes;
		expect(route.d).toBe('M 28 118 C 4 118, 4 464, 28 464');
	});

	it("a back route leaves from a box's own bottom", () => {
		const [route] = sized(grid([], [['delta', 'alpha', 'back']])).routes;
		// delta's bottom is 334, above its row's 380; alpha is entered at its middle, 14 below
		expect(route.d).toBe('M 436 334 L 436 504 L 10 504 L 10 118 L 28 118');
		expect(route.mark).toEqual([223, 504]);
	});

	it('the map is as tall as its rows and lanes', () => {
		const plain = sized(grid([['alpha', 'gamma']]));
		expect([plain.gridBottom, plain.width, plain.height]).toEqual([480, 545, 484]);
		const laned = sized(grid([], [['delta', 'alpha', 'back']]));
		expect([laned.gridBottom, laned.height]).toEqual([480, 518]);
	});
});

describe('map geometry: the wide size', () => {
	it('is FULL with a 280 px box', () => {
		expect(WIDE).toEqual({ ...FULL, w: 280 });
		// FULL and COMPACT are unchanged
		expect([FULL.w, FULL.h, COMPACT.w, COMPACT.h]).toEqual([210, 136, 132, 56]);
	});

	it('is chosen when a box draws a ticket, FULL otherwise, and COMPACT with a panel open', () => {
		const plans = (work: Work) =>
			['collector', 'exporter', 'infra'].map((r) => boxPlan(work, r));
		expect(mapSize(plans(KEPT), false)).toBe(WIDE);
		expect(mapSize(plans(NOT_READ), false)).toBe(WIDE);
		expect(mapSize(plans({ ...KEPT, tickets: [] }), false)).toBe(FULL);
		expect(mapSize([], false)).toBe(FULL);
		expect(mapSize(plans(KEPT), true)).toBe(COMPACT);
		expect(mapSize(plans({ ...KEPT, tickets: [] }), true)).toBe(COMPACT);
		// one ticket in one box is enough
		const one = { ...KEPT, tickets: KEPT.tickets.filter((t) => t.key === 'ENG-101') };
		expect(mapSize(plans(one), false)).toBe(WIDE);
	});

	it('places boxes 280 px wide with the same gaps', () => {
		const g = mapGeometry(WORK, mapLayout(WORK)!, WIDE);
		const f = mapGeometry(WORK, mapLayout(WORK)!, FULL);
		for (const [repo, box] of g.nodes) {
			expect(box.w).toBe(WIDE.w);
			const col = Math.round((f.nodes.get(repo)!.x - 28) / (FULL.w + FULL.colGap));
			expect(box.x).toBe(28 + col * (WIDE.w + WIDE.colGap));
		}
	});
});

describe('ticket and box heights', () => {
	const none: TicketParts = { rail: true, note: false, last: null, next: null, gone: false };
	const last = KEPT.tickets[0].commits[0];
	const next = KEPT.steps[0];

	it('a ticket is as tall as the parts it shows: each part adds the same px whatever else is there', () => {
		const toggles: [keyof TicketParts, unknown][] = [
			['gone', true],
			['last', last],
			['next', next]
		];
		const every: TicketParts[] = [];
		for (const rail of [true, false])
			for (const note of rail ? [true, false] : [false])
				for (const gone of [true, false])
					for (const l of [last, null])
						for (const n of [next, null])
							every.push({ rail, note, gone, last: l, next: n });
		for (const [key, on] of toggles) {
			const adds = new Set(
				every.map(
					(p) =>
						ticketHeight({ ...p, [key]: on }) -
						ticketHeight({ ...p, [key]: key === 'gone' ? false : null })
				)
			);
			expect(adds.size, key).toBe(1);
			expect([...adds][0], key).toBeGreaterThan(0);
		}
		// a note area adds height only to a rail
		const noteAdds = ticketHeight({ ...none, note: true }) - ticketHeight(none);
		expect(noteAdds).toBeGreaterThan(0);
		for (const p of every.filter((p) => p.rail && !p.note))
			expect(ticketHeight({ ...p, note: true }) - ticketHeight(p)).toBe(noteAdds);
	});

	it('a ticket with stages not read is short', () => {
		const unread = { ...none, rail: false };
		expect(ticketHeight(unread)).toBeLessThan(ticketHeight(none));
		expect(ticketHeight(unread)).toBeLessThan(ticketHeight({ ...none, note: true }));
		// NOT_READ's tickets are each shorter than the same ticket read in full
		for (const read of KEPT.tickets) {
			const notRead = NOT_READ.tickets.find((t) => t.key === read.key)!;
			expect(ticketHeight(ticketParts(NOT_READ, notRead)), read.key).toBeLessThan(
				ticketHeight(ticketParts(KEPT, read))
			);
		}
	});

	it("the head's text is the part's two lines and a line per feed", () => {
		const line = boxText(1) - boxText(0);
		expect(line).toBeGreaterThan(0);
		expect(boxText(2) - boxText(1)).toBe(line);
		expect(boxText(0)).toBeGreaterThanOrEqual(2 * line);
		// the head with two feeds still fits the old floor
		expect(BOX_HEAD + boxText(2)).toBeLessThanOrEqual(FULL.h);
	});

	it('a box is its head, its tickets and its repo lines, and never under FULL.h', () => {
		const base = boxPlan(KEPT, 'exporter');
		const empty: BoxPlan = {
			...base,
			shown: [],
			parts: [],
			more: 0,
			repoLast: null,
			repoNext: null
		};
		expect(boxHeight(empty)).toBe(FULL.h);
		const twoFeeds = [
			{ text: 'a', title: 'a' },
			{ text: 'b', title: 'b' }
		];
		expect(boxHeight({ ...empty, feeds: twoFeeds })).toBe(FULL.h);
		// above the floor every part adds its own px
		const lines: BoxPlan = { ...empty, more: 2, repoLast: last, repoNext: next };
		expect(boxHeight(lines)).toBe(BOX_HEAD + boxText(0) + REPO_MORE + REPO_LAST + REPO_NEXT);
		expect(boxHeight(lines) - boxHeight({ ...lines, more: 0 })).toBe(REPO_MORE);
		expect(boxHeight(lines) - boxHeight({ ...lines, repoLast: null })).toBe(REPO_LAST);
		expect(boxHeight(lines) - boxHeight({ ...lines, repoNext: null })).toBe(REPO_NEXT);
		const fed = { ...lines, feeds: [{ text: 'a', title: 'a' }] };
		expect(boxHeight(fed) - boxHeight(lines)).toBe(boxText(1) - boxText(0));
		const ticketed = { ...lines, shown: base.shown, parts: base.parts };
		expect(boxHeight(ticketed) - boxHeight(lines)).toBe(
			base.parts.reduce((sum, p) => sum + ticketHeight(p), 0)
		);
		expect(boxHeight(base)).toBe(
			BOX_HEAD +
				boxText(base.feeds.length) +
				base.parts.reduce((s, p) => s + ticketHeight(p), 0)
		);
	});
});
