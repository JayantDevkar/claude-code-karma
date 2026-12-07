import type { Work, WorkBranch, WorkPeer, WorkTicket } from '$lib/api-types';

/** A sub-ticket lives under the same Linear workspace as its Work; null when the Work is not a Linear issue */
export function linearUrl(work: Work, key: string): string | null {
	const base = work.url.match(/^(https:\/\/linear\.app\/[^/]+\/issue\/)/)?.[1];
	return base ? `${base}${key}` : null;
}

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

/** A worktree path, as opposed to a note such as "no worktree" or "no such branch in worker" */
export function isWorktreePath(where: string): boolean {
	return where.startsWith('/') || where.startsWith('~');
}

/** A linked branch that local-agent could not find */
export function isMissingBranch(where: string): boolean {
	return /^no such branch in |is not in the registry$/.test(where);
}

/** "~/…/api-sam-eng-102-export (clean)" → "api-sam-eng-102-export (clean)"; the row already names the repo */
export function shortWhere(where: string): string {
	const m = where.match(/^(.*?)(\s*\([^)]*\))?$/);
	const path = (m?.[1] ?? where).replace(/\/+$/, '');
	return `${path.split('/').pop() || path}${m?.[2] ?? ''}`;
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

export interface PeerExchange {
	asked: { when: string; by: string; text: string };
	/** null while the peer has not replied */
	replied: { when: string; text: string } | null;
}

/** A peer's last request and its reply, or null when it was never asked (or local-agent is older) */
export function peerExchange(peer: WorkPeer): PeerExchange | null {
	if (!peer.asked) return null;
	return {
		asked: { when: exchangeTime(peer.asked_at), by: peer.asked_by ?? '', text: peer.asked },
		replied: peer.replied ? { when: exchangeTime(peer.replied_at), text: peer.replied } : null
	};
}
