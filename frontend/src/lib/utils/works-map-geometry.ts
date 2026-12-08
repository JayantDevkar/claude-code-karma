import type { Work } from '$lib/api-types';
import type { BoxPlan, TicketParts } from '$lib/utils/works-chain';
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
	/** Length of each arrow's straight start, before it bends to its target */
	run: number;
}

export const FULL: MapSize = { w: 210, h: 136, colGap: 93, rowGap: 40, reach: 18, r: 10, run: 12 };
export const COMPACT: MapSize = { w: 132, h: 56, colGap: 24, rowGap: 40, reach: 16, r: 8, run: 0 };
/** FULL with room for a ticket's rail and credit */
export const WIDE: MapSize = { ...FULL, w: 280 };

/** Small with a panel open; wide when any box draws a ticket */
export function mapSize(plans: BoxPlan[], compact: boolean): MapSize {
	if (compact) return COMPACT;
	return plans.some((plan) => plan.shown.length > 0) ? WIDE : FULL;
}

/** A full box's border 2, py-1.5 12, name row 20 and who-works-here row 22 */
export const BOX_HEAD = 56;

/** The part's two 16 px lines, a 16 px line per feed, and 4 px spare */
export function boxText(feeds: number): number {
	return (2 + feeds) * 16 + 4;
}

/** A ticket's 6 + 1 + 6 of rule, its 18 px key line, and 4 px spare */
const TICKET_BASE = 35;
/** The "branch gone" chip's borders make the key line 20 */
const TICKET_GONE = 2;
/** Gap 6, then the rail's dot 18, label 16 and date 12 */
const TICKET_RAIL = 52;
/** The rail's two 12 px note lines */
const TICKET_NOTE = 24;
/** Gap 6 and the 16 px "Stages not read", in place of the rail */
const TICKET_UNREAD = 22;
/** Gap 6, then the subject 18 and the credit's two lines 36 */
const TICKET_LAST = 60;
/** Gap 6 and the 18 px Next line */
const TICKET_NEXT = 24;

/** A ticket's height in a map box, from what it shows */
export function ticketHeight(parts: TicketParts): number {
	return (
		TICKET_BASE +
		(parts.gone ? TICKET_GONE : 0) +
		(parts.rail ? TICKET_RAIL + (parts.note ? TICKET_NOTE : 0) : TICKET_UNREAD) +
		(parts.last ? TICKET_LAST : 0) +
		(parts.next ? TICKET_NEXT : 0)
	);
}

/** "and N more": 13 of rule, one 18 px line, and 4 px spare */
export const REPO_MORE = 35;
/** The repo's Last done: 13 of rule, the subject 18, the credit's two lines 36, and 4 px spare */
export const REPO_LAST = 71;
/** The repo's Next: 13 of rule, one 18 px line, and 4 px spare */
export const REPO_NEXT = 35;

/** A full box's height in px: its head, its tickets and its repo lines; never less than FULL.h */
export function boxHeight(plan: BoxPlan): number {
	const tickets = plan.parts.reduce((sum, parts) => sum + ticketHeight(parts), 0);
	const lines =
		(plan.more > 0 ? REPO_MORE : 0) +
		(plan.repoLast ? REPO_LAST : 0) +
		(plan.repoNext ? REPO_NEXT : 0);
	return Math.max(FULL.h, BOX_HEAD + boxText(plan.feeds.length) + tickets + lines);
}

const GUTTER = 28;
const PAD = 4;
/** A hand-off runs this far below the grey arrow */
const DROP = 14;
const LANE_DEPTH = 24;
const LANE_STEP = 22;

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

/** One arrow per pair of repos, however many feeds run between them */
export interface DrawnFlow {
	from: string;
	to: string;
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

const line = (to: Point): Segment => ({ to });

const apart = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1]);

/** Where on a path, between `lo` and `hi` in x (and at `y` when given), its number goes */
interface Stretch {
	lo: number;
	hi: number;
	y?: number;
}

/** The point of the stretch nearest its middle, by length along the path, at least `gap` from each mark in `taken` */
function markAlong(path: MapPath, stretch: Stretch, taken: Point[], gap: number): Point {
	const points = samplePath(path, 96);
	const length = [0];
	for (let i = 1; i < points.length; i++)
		length.push(length[i - 1] + apart(points[i - 1], points[i]));
	const fits = points
		.map((_, i) => i)
		.filter((i) => {
			const [x, y] = points[i];
			return (
				x >= stretch.lo && x <= stretch.hi && (stretch.y === undefined || y === stretch.y)
			);
		});
	if (!fits.length) return points[Math.floor(points.length / 2)];
	const middle = (length[fits[0]] + length[fits[fits.length - 1]]) / 2;
	fits.sort((i, j) => Math.abs(length[i] - middle) - Math.abs(length[j] - middle));
	const free = fits.find((i) => taken.every((m) => apart(m, points[i]) >= gap));
	return points[free ?? fits[0]];
}

/** Where every node, arrow and hand-off of the map goes, in px; `heights` gives a repo's box its own height */
export function mapGeometry(
	work: Work,
	layout: MapLayout,
	size: MapSize,
	heights?: Map<string, number>
): MapGeometry {
	const { w, colGap, rowGap, reach, run, r } = size;
	const left = (col: number) => GUTTER + col * (w + colGap);
	const height = (repo: string) => heights?.get(repo) ?? size.h;
	const rowH: number[] = Array(layout.rows).fill(0);
	for (const n of layout.nodes) rowH[n.row] = Math.max(rowH[n.row], height(n.repo));
	const tops = [PAD];
	for (let row = 1; row < layout.rows; row++) tops.push(tops[row - 1] + rowH[row - 1] + rowGap);
	const colOf = new Map(layout.nodes.map((n) => [n.repo, n.col]));
	const rowOf = new Map(layout.nodes.map((n) => [n.repo, n.row]));
	const nodes = new Map<string, Box>(
		layout.nodes.map((n) => [n.repo, { x: left(n.col), y: tops[n.row], w, h: height(n.repo) }])
	);
	const gridBottom = tops[layout.rows - 1] + rowH[layout.rows - 1];

	let lanes = 0;
	const lane = () => {
		const k = lanes++;
		return { low: gridBottom + LANE_DEPTH + k * LANE_STEP, shift: (k % 4) * 5 };
	};

	/** Right edge to left edge, `dy` below the middles or ending at `endY`; under the grid when a column lies between */
	function across(from: string, to: string, dy: number, inset: number, endY?: number) {
		const a = nodes.get(from)!;
		const b = nodes.get(to)!;
		const start: Point = [a.x + w, a.y + a.h / 2 + dy];
		const end: Point = [b.x - inset, endY ?? b.y + b.h / 2 + dy];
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
			const stretch: Stretch = { lo: down + r, hi: up - r, y: low };
			return { path: { start, segments }, stretch };
		}
		const bend = start[0] + run;
		const mid = (bend + end[0]) / 2;
		const segments: Segment[] = run ? [line([bend, start[1]])] : [];
		segments.push({ c1: [mid, start[1]], c2: [mid, end[1]], to: end });
		const stretch: Stretch = { lo: start[0] + r, hi: b.x - r };
		return { path: { start, segments }, stretch };
	}

	const pairs = new Map<string, { from: string; to: string }>();
	for (const { from, to } of layout.flows) pairs.set(JSON.stringify([from, to]), { from, to });

	// Arrows into one repo end apart, over the middle 60% of its edge, in the order of their sources' rows
	const endY = new Map<string, number>();
	const into = new Map<string, { from: string; to: string }[]>();
	for (const pair of pairs.values()) into.set(pair.to, [...(into.get(pair.to) ?? []), pair]);
	for (const [to, list] of into) {
		const b = nodes.get(to)!;
		list.sort(
			(p, q) =>
				rowOf.get(p.from)! - rowOf.get(q.from)! || colOf.get(p.from)! - colOf.get(q.from)!
		);
		list.forEach((pair, i) => {
			const at = list.length === 1 ? b.h / 2 : b.h * (0.2 + (0.6 * (i + 0.5)) / list.length);
			endY.set(JSON.stringify([pair.from, to]), b.y + at);
		});
	}

	const flows: DrawnFlow[] = [...pairs.values()].map(({ from, to }) => {
		const { path } = across(from, to, 0, 1, endY.get(JSON.stringify([from, to])));
		const end = path.segments[path.segments.length - 1].to;
		return {
			from,
			to,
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
		const { x, y, h } = nodes.get(repo)!;
		if (lowestRepos.has(repo)) return [[x + w / 2, y + h]];
		return [
			[x, y + h / 2 + DROP],
			[x - reach, y + h / 2 + DROP]
		];
	};

	const steps = new Map(work.steps.map((s) => [s.id, s]));
	const repeats = new Map<string, number>();
	const gap = 2 * r + 4;
	// A repeated forward hand-off between one pair runs beside the first, one number and a gap away, within the shorter box
	const lanesBeside = (h: number) =>
		[DROP, -DROP, DROP + gap, -DROP - gap, DROP + 2 * gap, -DROP - 2 * gap].filter(
			(dy) => Math.abs(dy) <= h / 2 - 2
		);
	const marks: Point[] = [];
	const routes: DrawnRoute[] = layout.routes.map((route) => {
		const step = steps.get(route.id);
		const open = !step || stepStatus(step).tone === 'open';
		const pair = JSON.stringify([route.shape, route.from, route.to]);
		const k = repeats.get(pair) ?? 0;
		repeats.set(pair, k + 1);
		const along = Math.min(0.5 + k * 0.18, 0.86);
		let path: MapPath;
		let mark: Point;
		if (route.shape === 'forward') {
			const beside = lanesBeside(Math.min(nodes.get(route.from)!.h, nodes.get(route.to)!.h));
			const dy = beside[k % beside.length];
			const drawn = across(route.from, route.to, dy, 0);
			path = drawn.path;
			mark = markAlong(path, drawn.stretch, marks, gap);
		} else if (route.shape === 'side') {
			const { x, y, h } = nodes.get(route.from)!;
			const target = nodes.get(route.to)!;
			const [y1, y2] = [y + h / 2 + DROP, target.y + target.h / 2 + DROP];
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
			const out = leg(route.from);
			const back = leg(route.to).reverse();
			const [sx, tx] = [out[out.length - 1][0], back[0][0]];
			const points: Point[] = [...out, [sx, low], [tx, low], ...back];
			path = { start: points[0], segments: points.slice(1).map(line) };
			mark = [(sx + tx) / 2, low];
		}
		marks.push(mark);
		return { n: route.n, open, path, d: pathD(path), mark };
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
