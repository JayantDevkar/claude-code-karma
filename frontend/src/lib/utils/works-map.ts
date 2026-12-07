import type { Work } from '$lib/api-types';
import { handoffs, workRepos } from '$lib/utils/works-view';

export interface MapNode {
	repo: string;
	col: number;
	row: number;
}

export interface MapFlow {
	from: string;
	to: string;
	label: string;
}

export interface MapRoute {
	n: number;
	id: string;
	from: string;
	to: string;
	shape: 'forward' | 'back' | 'side';
}

export interface MapLayout {
	nodes: MapNode[];
	flows: MapFlow[];
	routes: MapRoute[];
	cols: number;
	rows: number;
}

/** Repos in columns by what feeds what, with each hand-off routed; null when a plain list is the better picture */
export function mapLayout(work: Work): MapLayout | null {
	const repos = workRepos(work);
	const known = new Set(repos);

	const flows: MapFlow[] = work.parts.flatMap((p) =>
		p.feeds
			.filter((f) => known.has(p.repo) && known.has(f.repo))
			.map((f) => ({ from: p.repo, to: f.repo, label: f.label }))
	);
	if (flows.length === 0) return null;

	const feeders = new Map<string, string[]>();
	const targets = new Map<string, string[]>();
	for (const { from, to } of flows) {
		feeders.set(to, [...(feeders.get(to) ?? []), from]);
		targets.set(from, [...(targets.get(from) ?? []), to]);
	}

	// A repo nothing feeds starts in column 0; it is moved up against its first target below
	const col = new Map<string, number>();
	const walking = new Set<string>();
	let circular = false;
	const place = (repo: string): number => {
		const placed = col.get(repo);
		if (placed !== undefined) return placed;
		const above = feeders.get(repo);
		if (!above) {
			col.set(repo, 0);
			return 0;
		}
		if (walking.has(repo)) {
			circular = true;
			return 0;
		}
		walking.add(repo);
		const at = 1 + Math.max(...above.map(place));
		walking.delete(repo);
		col.set(repo, at);
		return at;
	};
	for (const repo of repos) place(repo);
	if (circular) return null;

	for (const repo of repos) {
		const below = targets.get(repo);
		if (below && !feeders.has(repo))
			col.set(repo, Math.min(...below.map((r) => col.get(r)!)) - 1);
	}

	const used = new Map<number, number>();
	const nodes = repos.map((repo) => {
		const c = col.get(repo) ?? 0;
		const row = used.get(c) ?? 0;
		used.set(c, row + 1);
		return { repo, col: c, row };
	});

	const routes: MapRoute[] = handoffs(work).flatMap((s, i) => {
		if (!known.has(s.repo) || !known.has(s.to_repo)) return [];
		const [from, to] = [col.get(s.repo)!, col.get(s.to_repo)!];
		const shape = to > from ? 'forward' : to < from ? 'back' : 'side';
		return [{ n: i + 1, id: s.id, from: s.repo, to: s.to_repo, shape }];
	});

	return {
		nodes,
		flows,
		routes,
		cols: Math.max(...nodes.map((n) => n.col)) + 1,
		rows: Math.max(...used.values())
	};
}
