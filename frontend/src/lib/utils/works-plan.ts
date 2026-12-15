// A Work's tickets as a path: done, now, next in the lead's order, later
import type { Work, WorkTicket } from '$lib/api-types';
import type { NeedItem } from './works-view';
import { lastCommit } from './works-chain';

export type Phase = 'done' | 'now' | 'next' | 'later';

export interface PlanItem {
	ticket: WorkTicket;
	phase: Phase;
	/** Merge date for done, place in the lead's order for next (1 = first) */
	rank: number;
	short: string;
	pr: string;
}

export interface PlanDep {
	from: string;
	to: string;
	/** Why: the words that name the other ticket */
	why: string;
}

const keyRe = (key: string) =>
	new RegExp(`(^|[^A-Za-z0-9-])${key.replace(/[-]/g, '\\-')}(?![0-9A-Za-z])`);

/** True when the text names the ticket by its key; FC-1 does not match FC-12 */
export function names(text: string, key: string): boolean {
	return keyRe(key).test(text);
}

/** "Diary: what a Work's sessions…" → "Diary" */
export function shortTitle(title: string): string {
	const cut = title.split(/: |\s\(|, /)[0].trim();
	return cut.length >= 4 ? cut : title;
}

/** "#80" from a branch's PR, a kept branch's PR, or "(PR #80)" in the title */
export function prOf(ticket: WorkTicket): string {
	const from = [...ticket.branches, ...ticket.kept_branches].map((b) => b.pr).find(Boolean) ?? '';
	return (from || ticket.title).match(/#\d+/)?.[0] ?? '';
}

/** FC-17 → 17, for an order that does not depend on string sorting */
const num = (key: string) => Number(key.match(/(\d+)\D*$/)?.[1] ?? 0);

/** The lead's newest plan first, then the plan it updates */
export function planSteps(work: Work): string[] {
	const h = work.handover;
	if (!h?.present) return [];
	return [...(h.newer?.next ?? []), ...h.next];
}

/** Ticket keys in the order the lead's plan names them */
export function leadOrder(work: Work): string[] {
	const keys = work.tickets.map((t) => t.key);
	const out: string[] = [];
	for (const step of planSteps(work)) {
		const hits = keys
			.map((k) => ({ k, at: step.search(keyRe(k)) }))
			.filter((h) => h.at >= 0)
			.sort((a, b) => a.at - b.at);
		for (const h of hits) if (!out.includes(h.k)) out.push(h.k);
	}
	return out;
}

export function phaseOf(ticket: WorkTicket): Phase | 'started' {
	if (ticket.reached === 'main') return 'done';
	if (ticket.reached === 'branch' || ticket.reached === 'pr' || ticket.reached === 'dev')
		return 'started';
	return ticket.commit_count ? 'started' : 'later';
}

const time = (iso: string) => {
	const t = Date.parse(iso);
	return Number.isNaN(t) ? 0 : t;
};

/** The started ticket with the newest commit: the one the lead holds now */
export function nowTicket(work: Work): WorkTicket | null {
	let best: WorkTicket | null = null;
	let bestAt = -1;
	for (const t of work.tickets) {
		if (phaseOf(t) !== 'started') continue;
		const at = time(lastCommit(t)?.at ?? '');
		if (at > bestAt) {
			best = t;
			bestAt = at;
		}
	}
	return best;
}

/** Every ticket once, in reading order: done by merge time, now, next by the lead's order, later by number */
export function planPath(work: Work): PlanItem[] {
	const order = leadOrder(work);
	const item = (ticket: WorkTicket, phase: Phase, rank: number): PlanItem => ({
		ticket,
		phase,
		rank,
		short: shortTitle(ticket.title || ticket.key),
		pr: prOf(ticket)
	});
	const mainAt = (t: WorkTicket) => time(t.stages.find((s) => s.stage === 'main')?.at ?? '');
	const done = work.tickets
		.filter((t) => phaseOf(t) === 'done')
		.sort((a, b) => mainAt(a) - mainAt(b) || num(a.key) - num(b.key))
		.map((t, i) => item(t, 'done', i + 1));
	const now = work.tickets
		.filter((t) => phaseOf(t) === 'started')
		.sort((a, b) => time(lastCommit(b)?.at ?? '') - time(lastCommit(a)?.at ?? ''))
		.map((t, i) => item(t, 'now', i + 1));
	const waiting = work.tickets.filter((t) => phaseOf(t) === 'later');
	const next = order
		.map((k) => waiting.find((t) => t.key === k))
		.filter((t): t is WorkTicket => !!t)
		.map((t, i) => item(t, 'next', i + 1));
	const later = waiting
		.filter((t) => !order.includes(t.key))
		.sort((a, b) => num(a.key) - num(b.key))
		.map((t, i) => item(t, 'later', i + 1));
	return [...done, ...now, ...next, ...later];
}

/** A ticket whose title names another unfinished ticket waits on it */
export function planDeps(work: Work): PlanDep[] {
	const out: PlanDep[] = [];
	for (const t of work.tickets) {
		if (t.reached === 'main') continue;
		for (const o of work.tickets) {
			if (o === t || o.reached === 'main' || !names(t.title, o.key)) continue;
			out.push({ from: o.key, to: t.key, why: t.title });
		}
	}
	return out;
}

/** Unchecked assumptions that name the ticket */
export function assumedFor(work: Work, key: string) {
	return work.assumptions.filter(
		(a) => a.state === 'not checked' && names(`${a.text} ${a.how}`, key)
	);
}

/** "21 h" or "3 d": from the first stage or commit to the last */
export function spanWords(work: Work): string {
	const times: number[] = [];
	for (const t of work.tickets) {
		for (const s of t.stages) if (s.at) times.push(time(s.at));
		for (const c of t.commits) times.push(time(c.at));
	}
	const real = times.filter(Boolean);
	if (real.length < 2) return '';
	const h = (Math.max(...real) - Math.min(...real)) / 3.6e6;
	return h < 48 ? `${Math.max(1, Math.round(h))} h` : `${Math.round(h / 24)} d`;
}

export interface WaitLine {
	id: string;
	kind: 'decide' | 'send' | 'need';
	text: string;
	sub: string;
	/** Where to answer it, if anywhere */
	href?: string;
	action: string;
	/** A draft to copy, for a message the lead wrote for you */
	copy?: string;
}

/** Everything in a Work's record that waits on you: the lead's questions and drafts, then the steps */
export function workWaits(work: Work, needs: NeedItem[]): WaitLine[] {
	if (work.closed) return [];
	const lines = work.asks?.lines ?? [];
	const asker = work.asks?.session ?? '';
	const at = asker ? `/s/${encodeURIComponent(asker)}` : undefined;
	return [
		...lines
			.filter((l) => l.sort === 'decide')
			.map((l) => ({
				id: `d:${l.n}`,
				kind: 'decide' as const,
				text: l.text,
				sub: l.pick ? `The lead would pick: ${l.pick}` : 'The lead made no pick: your call',
				href: at,
				action: "Answer in the lead's session"
			})),
		...lines
			.filter((l) => l.sort === 'send')
			.map((l) => ({
				id: `m:${l.n}`,
				kind: 'send' as const,
				text: l.text,
				sub: l.to ? `To ${l.to}, draft ready` : 'Draft ready',
				action: 'Copy the draft',
				copy: l.draft || undefined
			})),
		...needs.map((n, i) => ({
			id: `n:${i}`,
			kind: 'need' as const,
			text: n.text,
			sub: [n.word, n.ticket || n.repo].filter(Boolean).join(', '),
			href: n.href,
			action: 'Open'
		}))
	];
}
