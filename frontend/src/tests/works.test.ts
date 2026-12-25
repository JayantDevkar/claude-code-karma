import { describe, expect, it } from 'vitest';
import type { WorkBranch, WorkTicket } from '$lib/api-types';
import {
	branchMark,
	exchangeTime,
	isMissingBranch,
	isWorktreePath,
	linearUrl,
	shortWhere,
	ticketBranches
} from '$lib/utils/works';
import { WORK } from './fixtures/works-command-center';

const branch = (over: Partial<WorkBranch> = {}): WorkBranch => ({
	name: 'sam/eng-105-export-button',
	repo: 'web',
	where: '',
	pr: '',
	linked: false,
	stages: [],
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
	unread: false,
	reached: '',
	stages: [],
	kept_branches: [],
	commits: [],
	commit_count: 0,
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
			{
				name: 'sam/shared-queue',
				repo: 'worker',
				where: '',
				pr: '',
				linked: true,
				stages: []
			}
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

describe('exchangeTime', () => {
	it('writes a time as month, day and clock', () => {
		expect(exchangeTime('2026-12-06T12:00:00Z')).toMatch(/^Dec 6, /);
	});

	it('leaves out a time it cannot read', () => {
		expect(exchangeTime('')).toBe('');
		expect(exchangeTime('yesterday')).toBe('');
	});
});

describe('linearUrl', () => {
	it('gives the address of another ticket in the same workspace', () => {
		expect(linearUrl(WORK, 'ENG-104')).toBe('https://linear.app/x/issue/ENG-104');
		expect(
			linearUrl({ ...WORK, url: 'https://linear.app/x/issue/ENG-100/some-title' }, 'ENG-104')
		).toBe('https://linear.app/x/issue/ENG-104');
	});

	it('gives nothing when the Work is not a Linear issue', () => {
		for (const url of [
			'',
			'https://example.com/ENG-100',
			'http://linear.app/x/issue/ENG-100',
			'https://linear.app/x/project/p'
		]) {
			expect(linearUrl({ ...WORK, url }, 'ENG-104')).toBeNull();
		}
	});
});
