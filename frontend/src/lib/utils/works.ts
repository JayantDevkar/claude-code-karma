import type { WorkBranch, WorkTicket } from '$lib/api-types';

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
