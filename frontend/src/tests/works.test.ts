import { describe, expect, it } from 'vitest';
import type { WorkBranch, WorkTicket } from '$lib/api-types';
import {
	branchMark,
	isMissingBranch,
	isWorktreePath,
	shortWhere,
	ticketBranches
} from '$lib/utils/works';

const branch = (over: Partial<WorkBranch> = {}): WorkBranch => ({
	name: 'sam/eng-105-export-button',
	repo: 'web',
	where: '',
	pr: '',
	linked: false,
	...over
});

const ticket = (over: Partial<WorkTicket> = {}): WorkTicket => ({
	key: 'ENG-105',
	repo: 'web',
	title: 'Late data',
	status: 'In Progress',
	branches: [],
	links: [],
	karma_ticket: null,
	...over
});

describe('branchMark', () => {
	it('marks nothing on a branch found by name in the ticket repo', () => {
		expect(branchMark(branch(), 'web')).toBeNull();
	});

	it('marks a hand-linked branch, and names its repo when it is another one', () => {
		expect(branchMark(branch({ linked: true }), 'web')).toBe('linked');
		expect(branchMark(branch({ linked: true, repo: 'worker' }), 'web')).toBe(
			'linked, in worker'
		);
	});

	it('names the repo of an unlinked branch that lives elsewhere', () => {
		expect(branchMark(branch({ repo: 'worker' }), 'web')).toBe('in worker');
	});
});

describe('ticketBranches', () => {
	const links = [{ repo: 'worker', branch: 'sam/shared-queue' }];

	it('shows the joined branches as they are', () => {
		const found = [branch()];
		expect(ticketBranches(ticket({ branches: found, links }), true)).toBe(found);
	});

	it('falls back to the hand-linked branches without the joined view', () => {
		expect(ticketBranches(ticket({ links }), false)).toEqual([
			{ name: 'sam/shared-queue', repo: 'worker', where: '', pr: '', linked: true }
		]);
	});

	it('shows nothing when the joined view found no branch, even with links', () => {
		expect(ticketBranches(ticket({ links }), true)).toEqual([]);
	});
});

describe('where', () => {
	it('tells a worktree path from a note', () => {
		expect(isWorktreePath('/Users/me/repo-wt (clean)')).toBe(true);
		expect(isWorktreePath('~/repo-wt (2 changed)')).toBe(true);
		expect(isWorktreePath('no worktree')).toBe(false);
	});

	it('spots a linked branch local-agent could not find', () => {
		expect(isMissingBranch('no such branch in worker')).toBe(true);
		expect(isMissingBranch('worker is not in the registry')).toBe(true);
		expect(isMissingBranch('no worktree')).toBe(false);
	});

	it('keeps the folder name and the state', () => {
		expect(shortWhere('/Users/me/GitHub/worker-sam-eng-104 (clean)')).toBe(
			'worker-sam-eng-104 (clean)'
		);
		expect(shortWhere('~/wt/')).toBe('wt');
	});
});
