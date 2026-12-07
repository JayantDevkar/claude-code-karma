import type { Work, WorkBranch, WorkPeer, WorkStep, WorkTicket } from '$lib/api-types';

/** The branches to show for a ticket; without the joined view, the hand-linked ones are all that is known */
export function ticketBranches(ticket: WorkTicket, joined: boolean): WorkBranch[] {
	if (joined || ticket.branches.length) return ticket.branches;
	return (ticket.links ?? []).map((link) => ({
		name: link.branch,
		repo: link.repo || ticket.repo,
		where: '',
		pr: '',
		linked: true
	}));
}

/** "linked", "linked, in worker", or "in worker"; null for a branch found by name in the ticket's own repo */
export function branchMark(branch: WorkBranch, ticketRepo: string): string | null {
	const elsewhere = branch.repo && branch.repo !== ticketRepo ? `in ${branch.repo}` : '';
	if (branch.linked) return elsewhere ? `linked, ${elsewhere}` : 'linked';
	return elsewhere || null;
}

/** A linked branch that local-agent could not find */
export function isMissingBranch(where: string): boolean {
	return /^no such branch in |is not in the registry$/.test(where);
}

/** "Dec 6, 1:05 PM" in local time; empty for a missing or unreadable time */
export function exchangeTime(iso: string): string {
	const t = iso ? Date.parse(iso) : NaN;
	if (Number.isNaN(t)) return '';
	return new Date(t).toLocaleString('en-US', {
		month: 'short',
		day: 'numeric',
		hour: 'numeric',
		minute: '2-digit'
	});
}

/** The steps every peer shows, left to right, so every row reads the same way */
export const STEP_NAMES = ['asked', 'look', 'change', 'test', 'push', 'prove', 'reply'] as const;

/** A state's colour: grey idle, green working, blue waiting, purple when something waits on you */
export type Tone = 'idle' | 'working' | 'waiting' | 'needs';

export type StepMark = 'done' | 'skipped' | 'active' | 'waiting' | 'pending' | 'needs';

const WAIT_ON: Record<string, string> = {
	build: 'a build',
	deploy: 'a deploy',
	run: 'a run',
	checks: 'checks',
	timer: 'a timer'
};

/** "31 min", "2 h 5 min" or "just now" since an ISO time; empty for a missing or future time */
export function elapsed(iso: string | undefined, now: number): string {
	const t = iso ? Date.parse(iso) : NaN;
	if (Number.isNaN(t) || t > now + 60_000) return '';
	const min = Math.floor((now - t) / 60_000);
	if (min < 1) return 'just now';
	if (min < 60) return `${min} min`;
	const h = Math.floor(min / 60);
	return min % 60 ? `${h} h ${min % 60} min` : `${h} h`;
}

export interface HandBack {
	/** Text before the first numbered step */
	intro: string;
	steps: string[];
}

/** What a reply hands back, cut at "1. … 2. …"; text without numbered steps is one step */
export function handBack(text: string | undefined): HandBack | null {
	const t = (text ?? '').trim();
	if (!t) return null;
	const cuts: number[] = [];
	for (const m of t.matchAll(/(^|\s)(\d{1,2})\.\s/g)) {
		// Only 1, 2, 3 … in order, so "version 2. Then" mid-sentence is not a step
		if (Number(m[2]) === cuts.length + 1) cuts.push((m.index ?? 0) + m[1].length);
	}
	if (!cuts.length) return { intro: '', steps: [t] };
	return {
		intro: t.slice(0, cuts[0]).trim(),
		steps: cuts.map((c, i) =>
			t
				.slice(c, cuts[i + 1] ?? t.length)
				.replace(/^\d{1,2}\.\s+/, '')
				.trim()
		)
	};
}

export interface PeerStatus {
	tone: Tone;
	/** The chip: the state and how long it has lasted */
	label: string;
	/** One line: the question, or what the peer says it is doing */
	text: string;
	/** "1 of 2 answered" while a stretch of several requests is not all answered */
	note: string;
}

/** The one short status at the right of a peer's row */
export function peerStatus(peer: WorkPeer, now: number): PeerStatus {
	const tasks = peer.tasks ?? 0;
	const answered = peer.answered ?? 0;
	const note = tasks > 1 && answered < tasks ? `${answered} of ${tasks} answered` : '';
	const time = (iso?: string) => {
		const d = elapsed(iso, now);
		return d ? ` · ${d}` : '';
	};
	if (peer.needs || peer.state === 'blocked')
		return { tone: 'needs', label: `Needs you${time(peer.since)}`, text: peer.needs, note };
	const wait = (peer.steps ?? []).find((s) => s.state === 'waiting');
	if (wait) {
		const on = WAIT_ON[wait.on ?? ''] ?? (wait.on || 'something');
		return {
			tone: 'waiting',
			label: `Waiting on ${on}${time(wait.since)}`,
			text: peer.doing ?? '',
			note
		};
	}
	const back = handBack(peer.ready_for_you);
	if (back) {
		const n = back.steps.length;
		return { tone: 'needs', label: `${n} step${n === 1 ? '' : 's'} for you`, text: '', note };
	}
	if (peer.state === 'busy')
		return {
			tone: 'working',
			label: `Working${time(peer.since)}`,
			text: peer.doing ?? '',
			note
		};
	if (peer.state === 'idle')
		return {
			tone: 'idle',
			label: `Idle${time(peer.since || peer.replied_at)}`,
			text: peer.doing ?? '',
			note
		};
	const word = peer.state || 'state unknown';
	return { tone: 'idle', label: word[0].toUpperCase() + word.slice(1), text: '', note };
}

/** The lead's chip; null when local-agent did not say */
export function leadStatus(state: string | null): { tone: Tone; label: string } | null {
	if (!state) return null;
	if (state === 'busy') return { tone: 'working', label: 'Working' };
	if (state === 'blocked') return { tone: 'needs', label: 'Needs you' };
	return { tone: 'idle', label: state[0].toUpperCase() + state.slice(1) };
}

/** A step's mark; the step a blocked peer stopped on shows that it waits on you */
export function stepMark(step: WorkStep, peer: WorkPeer): StepMark {
	const blocked = !!peer.needs || peer.state === 'blocked';
	if (blocked && (step.state === 'active' || step.state === 'waiting')) return 'needs';
	return (
		(['done', 'skipped', 'active', 'waiting', 'pending'] as const).find(
			(s) => s === step.state
		) ?? 'pending'
	);
}

const MARK_WORDS: Record<StepMark, string> = {
	done: 'done',
	skipped: 'not needed',
	active: 'on it now',
	waiting: 'waiting',
	pending: 'not yet',
	needs: 'waiting on you'
};

const UNITS: Record<string, [string, string]> = {
	asked: ['request', 'requests'],
	reply: ['reply', 'replies']
};

/** "prove: waiting on a build since 4:59 PM · 3 calls" */
export function stepTitle(step: WorkStep, mark: StepMark): string {
	const on = mark === 'waiting' && step.on ? ` on ${WAIT_ON[step.on] ?? step.on}` : '';
	const since = mark === 'waiting' && step.since ? ` since ${exchangeTime(step.since)}` : '';
	const [one, many] = UNITS[step.name] ?? ['call', 'calls'];
	const count = step.count ? ` · ${step.count} ${step.count === 1 ? one : many}` : '';
	return `${step.name}: ${MARK_WORDS[mark]}${on}${since}${count}`;
}

export interface TrackRow {
	repo: string;
	/** null for a repo that has tickets but no peer */
	peer: WorkPeer | null;
	tickets: WorkTicket[];
}

/** One row per repo: the peers in the Work's order, then repos that have tickets and no peer */
export function trackRows(work: Work): TrackRow[] {
	const rows: TrackRow[] = work.peers.map((peer) => ({ repo: peer.repo, peer, tickets: [] }));
	for (const ticket of work.tickets) {
		let row = rows.find((r) => r.repo === ticket.repo);
		if (!row) {
			row = { repo: ticket.repo, peer: null, tickets: [] };
			rows.push(row);
		}
		row.tickets.push(ticket);
	}
	return rows;
}

/** A request without its [ASK] or [TASK] tag */
export function stripTag(text: string): string {
	return text.replace(/^\[(ASK|TASK|FYI)\]\s*/, '');
}

/** The request shown, whole when local-agent sends it, else its first line */
export function requestText(peer: WorkPeer): string {
	return stripTag((peer.request || peer.asked).trim());
}

/** Its reply, whole when local-agent sends it, else its first line; empty before it replies */
export function replyText(peer: WorkPeer): string {
	return (peer.reply || peer.replied).trim();
}
