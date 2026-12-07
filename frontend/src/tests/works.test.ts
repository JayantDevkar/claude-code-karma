import { describe, expect, it } from 'vitest';
import type { WorkBranch, WorkPeer, WorkTicket } from '$lib/api-types';
import {
	branchMark,
	exchangeTime,
	isMissingBranch,
	isWorktreePath,
	linearUrl,
	peerExchange,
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

const peer = (over: Partial<WorkPeer> = {}): WorkPeer => ({
	repo: 'api',
	name: 'api-peer',
	bg_id: 'b1',
	session_id: '',
	state: 'idle',
	needs: '',
	asked: '',
	asked_by: '',
	asked_at: '',
	replied: '',
	replied_at: '',
	tasks: 0,
	answered: 0,
	doing: '',
	since: '',
	routine: [],
	session: null,
	...over
});

describe('peerExchange', () => {
	it('shows nothing for a peer never asked, as with an older local-agent', () => {
		expect(peerExchange(peer())).toBeNull();
	});

	it('says who asked and that no reply came yet', () => {
		const talk = peerExchange(
			peer({ asked: '[TASK] Add the export button', asked_by: 'billing-lead' })
		);
		expect(talk).toEqual({
			asked: { when: '', by: 'billing-lead', text: '[TASK] Add the export button' },
			replied: null
		});
	});

	it('carries the reply and both times', () => {
		const talk = peerExchange(
			peer({
				asked: '[ASK] Is the queue drained?',
				asked_at: '2026-12-06T12:00:00Z',
				replied: 'ANSWER: yes, empty since noon',
				replied_at: '2026-12-06T12:05:00Z'
			})
		);
		expect(talk?.asked.when).toMatch(/^Dec 6, /);
		expect(talk?.replied).toEqual({
			when: exchangeTime('2026-12-06T12:05:00Z'),
			text: 'ANSWER: yes, empty since noon'
		});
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
