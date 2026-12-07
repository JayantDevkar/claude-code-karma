import type { Work } from '$lib/api-types';
import type { MapLayout } from '$lib/utils/works-map';
import { stepStatus } from '$lib/utils/works-view';

export interface MapSize {
	w: number;
	h: number;
	colGap: number;
	rowGap: number;
	/** How far a side arc reaches into the gutter left of its column */
	reach: number;
	/** Radius of a hand-off's number */
	r: number;
	/** Length of each arrow's straight start, which carries its label; 0 draws no labels */
	run: number;
}

export const FULL: MapSize = { w: 210, h: 112, colGap: 93, rowGap: 40, reach: 18, r: 10, run: 60 };
export const COMPACT: MapSize = { w: 132, h: 56, colGap: 24, rowGap: 40, reach: 16, r: 8, run: 0 };

const GUTTER = 28;
const PAD = 4;
/** A hand-off runs this far below the grey arrow */
const DROP = 14;
const LANE_DEPTH = 24;
const LANE_STEP = 22;
/** Label width estimate: 11 px text at a generous 6.2 px a character, 14 px a line */
const CHAR = 6.2;
const LINE = 14;

export type Point = [number, number];

export interface Box {
	x: number;
	y: number;
	w: number;
	h: number;
}

/** A straight line to `to`, or a cubic when `c1` and `c2` are set */
interface Segment {
	to: Point;
	c1?: Point;
	c2?: Point;
}

export interface MapPath {
	start: Point;
	segments: Segment[];
}

export interface DrawnFlow {
	from: string;
	to: string;
	/** Every feed between the pair, in record order */
	label: string;
	/** Where the label sits; null when labels are not drawn */
	box: Box | null;
	path: MapPath;
	d: string;
	head: string;
}

export interface DrawnRoute {
	n: number;
	/** Not confirmed: dashed amber */
	open: boolean;
	path: MapPath;
	d: string;
	mark: Point;
}

export interface MapGeometry {
	nodes: Map<string, Box>;
	flows: DrawnFlow[];
	routes: DrawnRoute[];
	gridBottom: number;
	width: number;
	height: number;
}

function cubicAt(p0: Point, p1: Point, p2: Point, p3: Point, t: number): Point {
	const u = 1 - t;
	const k = [u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t];
	return [0, 1].map((i) => k[0] * p0[i] + k[1] * p1[i] + k[2] * p2[i] + k[3] * p3[i]) as Point;
}

function pathD({ start, segments }: MapPath): string {
	const parts = segments.map(({ to, c1, c2 }) =>
		c1 && c2
			? `C ${c1[0]} ${c1[1]}, ${c2[0]} ${c2[1]}, ${to[0]} ${to[1]}`
			: `L ${to[0]} ${to[1]}`
	);
	return [`M ${start[0]} ${start[1]}`, ...parts].join(' ');
}

/** Points along the path, `perSegment` to each segment, its start included */
export function samplePath(path: MapPath, perSegment = 24): Point[] {
	const points: Point[] = [path.start];
	let from = path.start;
	for (const { to, c1, c2 } of path.segments) {
		for (let i = 1; i <= perSegment; i++) {
			const t = i / perSegment;
			points.push(
				c1 && c2
					? cubicAt(from, c1, c2, to, t)
					: [from[0] + (to[0] - from[0]) * t, from[1] + (to[1] - from[1]) * t]
			);
		}
		from = to;
	}
	return points;
}

/** The point at `x` on a path that only moves rightwards */
function pointAtX(path: MapPath, x: number): Point {
	let from = path.start;
	for (const { to, c1, c2 } of path.segments) {
		if (x >= from[0] && x <= to[0]) {
			if (!(c1 && c2)) {
				const t = to[0] === from[0] ? 0 : (x - from[0]) / (to[0] - from[0]);
				return [x, from[1] + (to[1] - from[1]) * t];
			}
			let [lo, hi] = [0, 1];
			for (let i = 0; i < 30; i++) {
				const mid = (lo + hi) / 2;
				if (cubicAt(from, c1, c2, to, mid)[0] < x) lo = mid;
				else hi = mid;
			}
			return cubicAt(from, c1, c2, to, (lo + hi) / 2);
		}
		from = to;
	}
	return from;
}

/** The height of a label `width` px wide, wrapped word by word */
export function labelHeight(text: string, width: number): number {
	const perLine = Math.max(1, Math.floor(width / CHAR));
	let lines = 1;
	let used = 0;
	for (const word of text.split(/\s+/).filter(Boolean)) {
		let rest = word.length;
		if (used && used + 1 + rest > perLine) {
			lines++;
			used = 0;
		} else if (used) used += 1;
		while (rest > perLine - used) {
			rest -= perLine - used;
			lines++;
			used = 0;
		}
		used += rest;
	}
	return lines * LINE + 2;
}

const line = (to: Point): Segment => ({ to });

function draw(work: Work, layout: MapLayout, size: MapSize, offset: number): MapGeometry {
	const { w, h, colGap, rowGap, reach, run } = size;
	const left = (col: number) => GUTTER + col * (w + colGap);
	const top = (row: number) => PAD + offset + row * (h + rowGap);
	const colOf = new Map(layout.nodes.map((n) => [n.repo, n.col]));
	const nodes = new Map<string, Box>(
		layout.nodes.map((n) => [n.repo, { x: left(n.col), y: top(n.row), w, h }])
	);
	const gridBottom = top(layout.rows - 1) + h;

	let lanes = 0;
	const lane = () => {
		const k = lanes++;
		return { low: gridBottom + LANE_DEPTH + k * LANE_STEP, shift: (k % 4) * 5 };
	};

	/** Right edge to left edge, `dy` below the middles; under the grid when a column lies between */
	function across(from: string, to: string, dy: number, inset: number) {
		const a = nodes.get(from)!;
		const b = nodes.get(to)!;
		const start: Point = [a.x + w, a.y + h / 2 + dy];
		const end: Point = [b.x - inset, b.y + h / 2 + dy];
		if (colOf.get(to)! - colOf.get(from)! > 1) {
			const { low, shift } = lane();
			const down = start[0] + run + 6 + shift;
			const up = b.x - 6 - shift;
			const segments = [
				line([down, start[1]]),
				line([down, low]),
				line([up, low]),
				line([up, end[1]]),
				line(end)
			];
			return { path: { start, segments }, under: [(down + up) / 2, low] as Point };
		}
		const bend = start[0] + run;
		const mid = (bend + end[0]) / 2;
		const segments: Segment[] = run ? [line([bend, start[1]])] : [];
		segments.push({ c1: [mid, start[1]], c2: [mid, end[1]], to: end });
		return { path: { start, segments }, under: null };
	}

	const pairs = new Map<string, { from: string; to: string; labels: string[] }>();
	for (const f of layout.flows) {
		const key = JSON.stringify([f.from, f.to]);
		const pair = pairs.get(key) ?? { from: f.from, to: f.to, labels: [] };
		if (f.label.trim()) pair.labels.push(f.label.trim());
		pairs.set(key, pair);
	}
	const outgoing = new Map<string, number>();
	for (const { from } of pairs.values()) outgoing.set(from, (outgoing.get(from) ?? 0) + 1);

	const stacked = new Map<string, number>();
	const flows: DrawnFlow[] = [...pairs.values()].map(({ from, to, labels }) => {
		const { path } = across(from, to, 0, 1);
		const end = path.segments[path.segments.length - 1].to;
		const joined = labels.join(' · ');
		const label = joined && (outgoing.get(from) ?? 0) > 1 ? `${to}: ${joined}` : joined;
		let box: Box | null = null;
		if (run && label) {
			const bw = run - 6;
			const bh = labelHeight(label, bw);
			const below = stacked.get(from) ?? 0;
			box = { x: path.start[0] + 4, y: path.start[1] - 3 - below - bh, w: bw, h: bh };
			stacked.set(from, below + bh + 2);
		}
		return {
			from,
			to,
			label,
			box,
			path,
			d: pathD(path),
			head: `M ${end[0] - 7} ${end[1] - 4} L ${end[0]} ${end[1]} L ${end[0] - 7} ${end[1] + 4} Z`
		};
	});

	const lowest = new Map<number, number>();
	for (const n of layout.nodes) lowest.set(n.col, Math.max(lowest.get(n.col) ?? 0, n.row));
	const lowestRepos = new Set(
		layout.nodes.filter((n) => lowest.get(n.col) === n.row).map((n) => n.repo)
	);
	/** Where a back route leaves a node: its bottom, or through its gutter when a node sits below */
	const leg = (repo: string): Point[] => {
		const { x, y } = nodes.get(repo)!;
		if (lowestRepos.has(repo)) return [[x + w / 2, y + h]];
		return [
			[x, y + h / 2 + DROP],
			[x - reach, y + h / 2 + DROP]
		];
	};

	const steps = new Map(work.steps.map((s) => [s.id, s]));
	const repeats = new Map<string, number>();
	const routes: DrawnRoute[] = layout.routes.map((r) => {
		const step = steps.get(r.id);
		const open = !step || stepStatus(step).tone === 'open';
		const pair = JSON.stringify([r.shape, r.from, r.to]);
		const k = repeats.get(pair) ?? 0;
		repeats.set(pair, k + 1);
		const along = Math.min(0.5 + k * 0.18, 0.86);
		let path: MapPath;
		let mark: Point;
		if (r.shape === 'forward') {
			const drawn = across(r.from, r.to, DROP, 0);
			path = drawn.path;
			const end = path.segments[path.segments.length - 1].to;
			mark = drawn.under ?? pointAtX(path, path.start[0] + (end[0] - path.start[0]) * along);
		} else if (r.shape === 'side') {
			const { x, y } = nodes.get(r.from)!;
			const target = nodes.get(r.to)!;
			const [y1, y2] = [y + h / 2 + DROP, target.y + h / 2 + DROP];
			const out = x - (reach * 4) / 3;
			const start: Point = [x, y1];
			const segment = {
				c1: [out, y1] as Point,
				c2: [out, y2] as Point,
				to: [x, y2] as Point
			};
			path = { start, segments: [segment] };
			mark = cubicAt(start, segment.c1, segment.c2, segment.to, along);
		} else {
			const { low } = lane();
			const out = leg(r.from);
			const back = leg(r.to).reverse();
			const [sx, tx] = [out[out.length - 1][0], back[0][0]];
			const points: Point[] = [...out, [sx, low], [tx, low], ...back];
			path = { start: points[0], segments: points.slice(1).map(line) };
			mark = [(sx + tx) / 2, low];
		}
		return { n: r.n, open, path, d: pathD(path), mark };
	});

	const bottom = lanes ? gridBottom + LANE_DEPTH + (lanes - 1) * LANE_STEP + size.r : gridBottom;
	return {
		nodes,
		flows,
		routes,
		gridBottom,
		width: left(layout.cols - 1) + w + PAD,
		height: bottom + PAD
	};
}

/** Where every node, arrow, label and hand-off of the map goes, in px */
export function mapGeometry(work: Work, layout: MapLayout, size: MapSize): MapGeometry {
	const first = draw(work, layout, size, 0);
	const highest = Math.min(
		PAD,
		...first.flows.flatMap((f) => (f.box ? [f.box.y] : [])),
		...first.routes.map((r) => r.mark[1] - size.r)
	);
	return highest < PAD ? draw(work, layout, size, PAD - highest) : first;
}
