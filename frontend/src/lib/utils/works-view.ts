import type { Work, WorkPeer, WorkStepRec, WorkTask } from '$lib/api-types';

export type ViewTone = 'needs' | 'working' | 'waiting' | 'idle' | 'open';

export interface Scope {
	repo?: string;
	ticket?: string;
}

export interface NeedItem {
	work: Work;
	word: string;
	text: string;
	at: string;
	href: string;
	/** The repo the item belongs to; empty when it belongs to no one repo */
	repo: string;
	/** The ticket the item belongs to; empty when it belongs to none */
	ticket: string;
	/** A recorded step, an agent's question, or a line lifted from a task's reply */
	from: 'step' | 'agent' | 'reply';
	step?: WorkStepRec;
	/** The task a hand-back or a left-to-you line was lifted from */
	task?: WorkTask;
}

const PR_WORDS = /^PR #(\d+)\s+(\w+)/;

/** NaN for an empty or unreadable time */
function timeOf(iso: string): number {
	return iso ? Date.parse(iso) : NaN;
}

/** "just now", "12 min", "3 h", "2 d"; empty for a missing, unreadable or well-ahead time */
export function age(iso: string, now: number): string {
	const t = timeOf(iso);
	if (Number.isNaN(t)) return '';
	const ms = now - t;
	if (ms < -60_000) return '';
	if (ms < 60_000) return 'just now';
	const minutes = Math.floor(ms / 60_000);
	if (minutes < 60) return `${minutes} min`;
	const hours = Math.floor(minutes / 60);
	return hours < 24 ? `${hours} h` : `${Math.floor(hours / 24)} d`;
}

/** "just now" or "3 h ago", for a sentence; empty when `age` is */
export function ago(iso: string, now: number): string {
	const a = age(iso, now);
	return !a || a === 'just now' ? a : `${a} ago`;
}

const hasEvidence = (step: WorkStepRec) => step.evidence.trim() !== '';

const isProven = (step: WorkStepRec) => step.state === 'proven' && hasEvidence(step);

/** Done or proven, whether or not it says how it knows */
export function isSettled(step: WorkStepRec): boolean {
	return step.state === 'done' || step.state === 'proven';
}

const asksTheUser = (step: WorkStepRec) =>
	step.owner_kind === 'user' && step.ready && step.state === 'proposed';

export function stepStatus(step: WorkStepRec): { label: string; tone: ViewTone } {
	if (step.state === 'claimed') return { label: 'Claimed', tone: 'idle' };
	if (step.kind === 'check') {
		return isProven(step)
			? { label: 'Proven', tone: 'idle' }
			: { label: 'Not proven yet', tone: 'open' };
	}
	if (step.kind === 'handoff') {
		return isProven(step)
			? { label: 'Matched', tone: 'idle' }
			: { label: 'Not confirmed', tone: 'open' };
	}
	if (isSettled(step)) {
		return hasEvidence(step)
			? { label: 'Done', tone: 'idle' }
			: { label: 'Not confirmed', tone: 'open' };
	}
	if (step.state === 'approved') return { label: 'Approved', tone: 'waiting' };
	if (asksTheUser(step)) return { label: 'Needs you', tone: 'needs' };
	if (step.state === 'proposed') return { label: step.ready ? 'Next' : 'Later', tone: 'idle' };
	return { label: step.raw_state || 'Unknown', tone: 'idle' };
}

const NEED_WORDS: Record<string, string> = {
	decision: 'Decide',
	approval: 'Approve',
	merge: 'Merge',
	message: 'Send',
	check: 'Check',
	handoff: 'Confirm'
};

/** The verb for what a step asks of the user */
export function needWord(step: WorkStepRec): string {
	return NEED_WORDS[step.kind] ?? 'Do';
}

export function ownerWords(step: WorkStepRec): string {
	switch (step.owner_kind) {
		case 'peer':
			return step.repo ? `${step.repo} agent` : 'agent';
		case 'lead':
			return 'lead';
		case 'user':
			return 'you';
		case 'person':
			return step.owner_name;
		default:
			return step.raw_owner;
	}
}

function inScope(repo: string, ticket: string, scope?: Scope): boolean {
	return (!scope?.repo || repo === scope.repo) && (!scope?.ticket || ticket === scope.ticket);
}

/** Oldest first; a time that is empty or unreadable goes last */
function byAt(a: { at: string }, b: { at: string }): number {
	const [x, y] = [timeOf(a.at), timeOf(b.at)].map((t) => (Number.isNaN(t) ? Infinity : t));
	return x === y ? 0 : x < y ? -1 : 1;
}

/** The recorded steps the user owns that can start now */
export function needsYou(work: Work, scope?: Scope): WorkStepRec[] {
	if (work.closed) return [];
	return work.steps.filter((s) => asksTheUser(s) && inScope(s.repo, s.ticket, scope)).sort(byAt);
}

/** The recorded lead, else the leading session's name, else the lead session's first 8 characters; empty when none */
export function leadName(work: Work): string {
	const leading = work.sessions.find((s) => s.leads)?.name ?? '';
	return work.lead || leading || work.lead_session.slice(0, 8);
}

export function workHref(work: Work): string {
	return `/works/${encodeURIComponent(work.key)}`;
}

export function repoHref(work: Work, repo: string, ticket?: string): string {
	const base = `${workHref(work)}/${encodeURIComponent(repo)}`;
	return ticket ? `${base}/${encodeURIComponent(ticket)}` : base;
}

export function stepHref(work: Work, step: WorkStepRec): string {
	return step.repo ? repoHref(work, step.repo, step.ticket || undefined) : workHref(work);
}

/** True when a step is something to do; done-when checks are not */
export function hasActionSteps(work: Work): boolean {
	return work.steps.some((s) => s.kind !== 'check');
}

/** An open Work with steps to do, where local-agent did not say which are next */
export function nextUnknown(work: Work): boolean {
	return !work.closed && hasActionSteps(work) && !work.next_known;
}

/** When a task was asked, for ordering; a missing or unreadable time is lowest */
function askedTime(task: WorkTask): number {
	const time = timeOf(task.asked_at);
	return Number.isNaN(time) ? -Infinity : time;
}

/** Newest asked first; among tasks asked at the same time, the one recorded last comes first */
export function latestFirst(tasks: WorkTask[]): WorkTask[] {
	return tasks
		.map((task, i) => ({ task, i }))
		.sort((a, b) => {
			const [x, y] = [askedTime(a.task), askedTime(b.task)];
			return x === y ? b.i - a.i : y < x ? -1 : 1;
		})
		.map(({ task }) => task);
}

/** The task of a repo that was asked last; null when the repo has none */
export function latestTask(work: Work, repo: string): WorkTask | null {
	return latestFirst(work.tasks.filter((t) => t.repo === repo))[0] ?? null;
}

/** Steps for you, agents waiting on you, then (until action steps are recorded) hand-backs and open choices */
export function needItems(work: Work, scope?: Scope): NeedItem[] {
	if (work.closed) return [];
	const items: NeedItem[] = needsYou(work, scope).map((step) => ({
		work,
		word: needWord(step),
		text: step.text,
		at: step.at,
		href: stepHref(work, step),
		repo: step.repo,
		ticket: step.ticket,
		from: 'step',
		step
	}));
	for (const peer of work.peers) {
		if (!peer.needs || (scope?.repo && peer.repo !== scope.repo)) continue;
		items.push({
			work,
			word: 'Answer',
			text: peer.needs,
			at: peer.since,
			href: peer.repo ? repoHref(work, peer.repo) : workHref(work),
			repo: peer.repo,
			ticket: '',
			from: 'agent'
		});
	}
	if (hasActionSteps(work)) return items;
	const fromReply = (task: WorkTask, word: string, text: string): NeedItem => ({
		work,
		word,
		text,
		at: task.answered_at,
		href: repoHref(work, task.repo, task.ticket || undefined),
		repo: task.repo,
		ticket: task.ticket,
		from: 'reply',
		task
	});
	const latest = new Map<string, WorkTask>();
	for (const task of work.tasks) {
		const prior = latest.get(task.repo);
		if (!prior || askedTime(task) >= askedTime(prior)) latest.set(task.repo, task);
	}
	for (const task of latest.values()) {
		if (task.ready_for_you && inScope(task.repo, task.ticket, scope))
			items.push(fromReply(task, 'Handed back', task.ready_for_you));
	}
	for (const task of work.tasks) {
		if (!inScope(task.repo, task.ticket, scope)) continue;
		for (const line of task.open) items.push(fromReply(task, 'Left to you', line));
	}
	return items;
}

export function allNeeds(works: Work[]): NeedItem[] {
	return works.flatMap((w) => needItems(w)).sort(byAt);
}

/** Repos in the order of the record's parts, peers and tickets, then those only a step or task names */
export function workRepos(work: Work): string[] {
	const repos = [
		...[...work.parts, ...work.peers, ...work.tickets].map((x) => x.repo),
		...work.steps.flatMap((s) => [s.repo, s.to_repo]),
		...work.tasks.map((t) => t.repo)
	];
	return [...new Set(repos.filter(Boolean))];
}

/** One agent's own state, in tone and words; the first rule that holds wins */
export function peerState(work: Work, peer: WorkPeer): { tone: ViewTone; label: string } {
	if (work.closed) return { tone: 'idle', label: 'Closed' };
	if (peer.needs) return { tone: 'needs', label: 'Needs you' };
	if (peer.state === 'busy') return { tone: 'working', label: 'Working' };
	if (peer.routine.some((r) => r.state === 'waiting'))
		return { tone: 'waiting', label: 'Waiting' };
	if (peer.state === 'idle') return { tone: 'idle', label: 'Idle' };
	const word = peer.state.trim() || 'state unknown';
	return { tone: 'idle', label: word[0].toUpperCase() + word.slice(1) };
}

/** A repo's state: closed, then anything that needs you, then its agents' own states */
export function repoState(work: Work, repo: string): { tone: ViewTone; label: string } {
	if (work.closed) return { tone: 'idle', label: 'Closed' };
	if (needItems(work, { repo }).length) return { tone: 'needs', label: 'Needs you' };
	const states = work.peers.filter((p) => p.repo === repo).map((p) => peerState(work, p));
	if (!states.length) return { tone: 'idle', label: 'No agent' };
	return (
		states.find((s) => s.tone === 'working') ??
		states.find((s) => s.tone === 'waiting') ??
		states.find((s) => s.label === 'Idle') ??
		states[0]
	);
}

export function repoTone(work: Work, repo: string): ViewTone {
	return repoState(work, repo).tone;
}

/** A Work's state: closed, then what needs you, a busy agent, a busy lead, unknown next steps, else idle */
export function workChip(work: Work): { tone: ViewTone; label: string } {
	if (work.closed) return { tone: 'idle', label: 'Closed' };
	const needs = needItems(work).length;
	if (needs) return { tone: 'needs', label: needs === 1 ? '1 needs you' : `${needs} need you` };
	if (workRepos(work).some((repo) => repoTone(work, repo) === 'working'))
		return { tone: 'working', label: 'Working' };
	if (work.lead_busy) return { tone: 'working', label: 'Lead busy' };
	if (nextUnknown(work)) return { tone: 'open', label: 'Next steps unknown' };
	return { tone: 'idle', label: 'Idle' };
}

export function handoffs(work: Work): WorkStepRec[] {
	return work.steps.filter((s) => s.kind === 'handoff');
}

export function checks(work: Work): WorkStepRec[] {
	return work.steps.filter((s) => s.kind === 'check');
}

export function workCounts(
	work: Work,
	joined: boolean
): {
	prsOpen: number;
	prsMerged: number;
	ticketsNoBranch: number;
	checks: number;
	checksProven: number;
	needs: number;
} {
	const prs = new Map<string, string>();
	for (const ticket of work.tickets) {
		for (const branch of ticket.branches) {
			const m = PR_WORDS.exec(branch.pr);
			if (m) prs.set(`${branch.repo || ticket.repo}#${m[1]}`, m[2].toLowerCase());
		}
	}
	const states = [...prs.values()];
	const all = checks(work);
	return {
		prsOpen: states.filter((s) => s === 'open').length,
		prsMerged: states.filter((s) => s === 'merged').length,
		ticketsNoBranch: joined ? work.tickets.filter((t) => !t.branches.length).length : 0,
		checks: all.length,
		checksProven: all.filter(isProven).length,
		needs: needItems(work).length
	};
}

/** 1 all Works, 2 one Work, 3 one repo, 4 one ticket */
export function layerOf(params: { key?: string; repo?: string; ticket?: string }): 1 | 2 | 3 | 4 {
	if (!params.key) return 1;
	if (!params.repo) return 2;
	return params.ticket ? 4 : 3;
}

/** The page one layer up, ignoring a trailing slash; null at the top */
export function parentPath(pathname: string): string | null {
	const path = pathname.replace(/\/+$/, '');
	const cut = path.lastIndexOf('/');
	return cut > 0 ? path.slice(0, cut) : null;
}

export function changedSince(
	work: Work,
	seenIso: string
): { tasks: number; decisions: number; steps: number } {
	const seen = timeOf(seenIso);
	const later = (iso: string) => {
		const t = timeOf(iso);
		return !Number.isNaN(seen) && !Number.isNaN(t) && t > seen;
	};
	return {
		tasks: work.tasks.filter((t) => later(t.asked_at) || later(t.answered_at)).length,
		decisions: work.decisions.filter((d) => later(d.at)).length,
		steps: work.steps.filter((s) => later(s.at)).length
	};
}
