import type {
	TaskProof,
	Work,
	WorkCommit,
	WorkSession,
	WorkStage,
	WorkStepRec,
	WorkTicket
} from '$lib/api-types';
import { isSettled, workRepos } from '$lib/utils/works-view';

export const STAGES = ['branch', 'pr', 'dev', 'main'] as const;
export type Stage = (typeof STAGES)[number];

export const STAGE_LABEL: Record<Stage, string> = {
	branch: 'branch',
	pr: 'PR',
	dev: 'on dev',
	main: 'on main'
};

export type Column = 'none' | Stage | 'unread';

export const COLUMN_LABEL: Record<Column, string> = {
	none: 'not started',
	...STAGE_LABEL,
	unread: 'not read'
};

/** The most tickets a map box shows */
const BOX_TICKETS = 3;

const COLUMN_ORDER: Column[] = ['none', 'unread', ...STAGES];

function isStage(name: string): name is Stage {
	return (STAGES as readonly string[]).includes(name);
}

/** null when the Work was not read; 'unread' for a ticket whose stages are not known */
export function ticketColumn(work: Work, ticket: WorkTicket): Column | null {
	if (work.read === 'none') return null;
	if (ticket.unread) return 'unread';
	return isStage(ticket.reached) ? ticket.reached : 'none';
}

/** "no branch" when the ticket has no live branch */
export function notStartedWord(ticket: WorkTicket): 'no branch' | 'branch, no commits' {
	return ticket.branches.length ? 'branch, no commits' : 'no branch';
}

/** "Dec 6" in local time; empty for a missing or unreadable time */
export function stageDate(iso: string): string {
	const t = iso ? Date.parse(iso) : NaN;
	if (Number.isNaN(t)) return '';
	return new Date(t).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

export interface RailStop {
	stage: Stage;
	label: string;
	state: 'filled' | 'hollow' | 'empty' | 'lost';
	furthest: boolean;
	date: string;
	note:
		| ''
		| 'first seen'
		| 'latest commit'
		| 'not recorded'
		| 'no longer on dev'
		| 'no longer on main';
}

function stopNote(found: WorkStage, stage: Stage): RailStop['note'] {
	if (found.lost) {
		return stage === 'dev' || stage === 'main' ? `no longer on ${stage}` : '';
	}
	if (found.at_kind === 'first_seen') return 'first seen';
	return found.at_kind === 'latest_commit' ? 'latest commit' : '';
}

/** Always four stops, in STAGES order */
export function railStops(stages: WorkStage[]): RailStop[] {
	const found = new Map<string, WorkStage>();
	for (const s of stages) if (!found.has(s.stage)) found.set(s.stage, s);
	const filled = STAGES.map((name) => {
		const s = found.get(name);
		return !!s && !s.lost;
	});
	const furthest = filled.lastIndexOf(true);
	return STAGES.map((stage, i) => {
		const s = found.get(stage);
		const base = { stage, label: STAGE_LABEL[stage], furthest: i === furthest };
		if (s) {
			const state = s.lost ? 'lost' : 'filled';
			return { ...base, state, date: stageDate(s.at), note: stopNote(s, stage) };
		}
		return i < furthest
			? { ...base, state: 'hollow', date: '', note: 'not recorded' }
			: { ...base, state: 'empty', date: '', note: '' };
	});
}

/** A stop of the rail has a note, so the rail has a note area */
export function railNoted(stops: RailStop[]): boolean {
	return stops.some((stop) => stop.note !== '');
}

/** "branch reached Dec 3; PR not recorded; on dev reached Dec 6; on main not reached" */
export function railText(stops: RailStop[]): string {
	return stops
		.map((stop) => {
			if (stop.state === 'hollow') return `${stop.label} not recorded`;
			if (stop.state === 'empty') return `${stop.label} not reached`;
			const way =
				stop.note === 'first seen' || stop.note === 'latest commit' ? stop.note : 'reached';
			const text = [stop.label, way, stop.date].filter(Boolean).join(' ');
			return stop.state === 'lost' ? `${text}, ${stop.note || 'lost'}` : text;
		})
		.join('; ');
}

/** A, B … Z, then AA, AB …; empty for a place below zero */
export function sessionLetter(index: number): string {
	let n = index + 1;
	let letters = '';
	while (n > 0) {
		letters = String.fromCharCode(65 + ((n - 1) % 26)) + letters;
		n = Math.floor((n - 1) / 26);
	}
	return letters;
}

export interface Credit {
	mark: 'solid' | 'ring' | 'dashed';
	letter: string;
	words: string;
	/** The part of `words` that names the session; empty when `words` names none */
	name: string;
	session: WorkSession | null;
}

/** Who a commit is credited to and how sure that is; the first rule that holds wins */
export function credit(
	work: Work,
	c: { way: string; raw_way?: string; session?: string; who: string }
): Credit {
	const id = c.session ?? '';
	if (c.way === 'none' || !id) {
		return { mark: 'dashed', letter: '', words: 'no session found', name: '', session: null };
	}
	const index = work.sessions.findIndex((s) => s.id === id);
	const session = index >= 0 ? work.sessions[index] : null;
	const found = { letter: index >= 0 ? sessionLetter(index) : '', session };
	const name = c.who || session?.name || id.slice(0, 8);
	if (c.way === 'timing') {
		return { mark: 'ring', words: `${name} · by timing`, name, ...found };
	}
	if (work.read === 'kept' && !session) {
		return {
			mark: 'dashed',
			words: `${id.slice(0, 8)} · not in this Work's list`,
			name: '',
			...found
		};
	}
	if (c.way === 'other') {
		return {
			mark: 'ring',
			words: [name, c.raw_way].filter(Boolean).join(' · '),
			name,
			...found
		};
	}
	return { mark: 'solid', words: name, name, ...found };
}

/** "commit a1a1a1a is on dev · eng-100-exporter · Dec 6", or "" when the id or the branch is missing */
export function proofLine(work: Work, proof: TaskProof): string {
	const names = proof.names.trim().slice(0, 7);
	const branch = proof.branch.trim();
	if (!names || !branch) return '';
	return [`commit ${names} is on ${branch}`, credit(work, proof).words, stageDate(proof.at)]
		.filter(Boolean)
		.join(' · ');
}

/** The lines a task's proofs draw; a proof that cannot be written whole draws none */
export function proofLines(work: Work, proofs: TaskProof[]): string[] {
	return proofs.map((proof) => proofLine(work, proof)).filter(Boolean);
}

/** Words for a commit that is no longer where it was made; empty for one that is */
export function foundWords(c: Pick<WorkCommit, 'found' | 'raw_found'>): string {
	if (c.found === 'gone') return 'gone with its branch';
	if (c.found === 'rewritten') return 'rewritten';
	return c.found === 'other' ? c.raw_found : '';
}

export function lastCommit(ticket: WorkTicket): WorkCommit | null {
	return ticket.commits[0] ?? null;
}

/** The first step of that repo and ticket (no ticket: one with no ticket) that can start now */
export function nextStep(work: Work, repo: string, ticket = ''): WorkStepRec | null {
	return (
		work.steps.find(
			(s) =>
				s.repo === repo &&
				s.ticket === ticket &&
				s.ready &&
				!isSettled(s) &&
				s.kind !== 'check'
		) ?? null
	);
}

export interface TicketParts {
	/** false: the one line "Stages not read" in place of the rail */
	rail: boolean;
	/** A stop of the rail has a note */
	note: boolean;
	last: WorkCommit | null;
	next: WorkStepRec | null;
	/** The "branch gone" chip */
	gone: boolean;
}

/** What a ticket block shows; its height and its render both follow this */
export function ticketParts(work: Work, ticket: WorkTicket): TicketParts {
	const column = ticketColumn(work, ticket);
	const rail = column !== null && column !== 'unread';
	return {
		rail,
		note: rail && railNoted(railStops(ticket.stages)),
		last: lastCommit(ticket),
		next: nextStep(work, ticket.repo, ticket.key),
		gone: ticket.branches.length === 0 && ticket.kept_branches.some((b) => b.mark === 'gone')
	};
}

export interface FeedLine {
	text: string;
	title: string;
}

/** What a repo feeds among the Work's repos, at most two lines; the full text is in each title */
export function feedLines(work: Work, repo: string): FeedLine[] {
	const known = new Set(workRepos(work));
	const targets = new Map<string, string[]>();
	for (const part of work.parts.filter((p) => p.repo === repo)) {
		for (const feed of part.feeds.filter((f) => known.has(f.repo))) {
			const labels = targets.get(feed.repo) ?? [];
			if (feed.label.trim()) labels.push(feed.label.trim());
			targets.set(feed.repo, labels);
		}
	}
	const lines = [...targets].map(([to, labels]) =>
		labels.length ? `→ ${to}: ${labels.join(' · ')}` : `→ ${to}`
	);
	if (lines.length <= 2) return lines.map((text) => ({ text, title: text }));
	return [
		{ text: lines[0], title: lines[0] },
		{ text: `→ and ${lines.length - 1} more`, title: lines.slice(1).join('\n') }
	];
}

export interface BoxPlan {
	shown: WorkTicket[];
	/** What each shown ticket shows, in the same order */
	parts: TicketParts[];
	more: number;
	repoLast: WorkCommit | null;
	repoNext: WorkStepRec | null;
	feeds: FeedLine[];
}

/** What a repo's map box shows: `cap` of its tickets least far first, a repo-level last done and next, and its feeds */
export function boxPlan(work: Work, repo: string, cap = BOX_TICKETS): BoxPlan {
	const rank = (t: WorkTicket) => COLUMN_ORDER.indexOf(ticketColumn(work, t) ?? 'none');
	const tickets = work.tickets.filter((t) => t.repo === repo).sort((a, b) => rank(a) - rank(b));
	const shown = tickets.slice(0, cap);
	const last = work.repo_last.find((c) => c.repo === repo) ?? null;
	const carried = !!last && shown.some((t) => lastCommit(t)?.id === last.id);
	return {
		shown,
		parts: shown.map((t) => ticketParts(work, t)),
		more: tickets.length - shown.length,
		repoLast: carried ? null : last,
		repoNext: nextStep(work, repo),
		feeds: feedLines(work, repo)
	};
}

export interface RepoWorker {
	session: WorkSession | null;
	id: string;
	who: string;
	commits: number;
	timing: number;
	lastAt: string;
	replacedAt: string;
	/** A live agent of the repo, from the Work's peers */
	agent: boolean;
}

/** The repo's live agents, then the sessions credited there, then replaced agents not yet listed */
export function repoWorkers(work: Work, repo: string): RepoWorker[] {
	const byId = new Map(work.sessions.map((s) => [s.id, s]));
	const credits = work.repo_credits.filter((c) => c.repo === repo);
	const listed = new Set<string>();
	const rows: RepoWorker[] = [];
	const add = (row: RepoWorker) => {
		rows.push(row);
		listed.add(row.id);
	};
	for (const peer of work.peers.filter((p) => p.repo === repo)) {
		const row = credits.find((c) => c.session === peer.session_id);
		add({
			session: byId.get(peer.session_id) ?? null,
			id: peer.session_id,
			who: peer.name,
			commits: row?.commits ?? 0,
			timing: row?.timing ?? 0,
			lastAt: row?.last_at ?? '',
			replacedAt: '',
			agent: true
		});
	}
	for (const row of credits) {
		if (!row.session || listed.has(row.session)) continue;
		const session = byId.get(row.session) ?? null;
		add({
			session,
			id: row.session,
			who: row.who || session?.name || '',
			commits: row.commits,
			timing: row.timing,
			lastAt: row.last_at,
			replacedAt: session?.replaced_at ?? '',
			agent: false
		});
	}
	for (const s of work.sessions) {
		if (s.how !== 'agent' || s.repo !== repo || !s.replaced_at || listed.has(s.id)) continue;
		add({
			session: s,
			id: s.id,
			who: s.name,
			commits: 0,
			timing: 0,
			lastAt: '',
			replacedAt: s.replaced_at,
			agent: false
		});
	}
	return rows;
}

export function isOneRepo(work: Work): boolean {
	return workRepos(work).length === 1;
}
