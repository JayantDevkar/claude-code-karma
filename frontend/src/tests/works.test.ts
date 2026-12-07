import { describe, expect, it } from 'vitest';
import type { Work, WorkBranch, WorkPeer, WorkStep, WorkTicket } from '$lib/api-types';
import {
	STEP_NAMES,
	branchMark,
	elapsed,
	exchangeTime,
	handBack,
	isMissingBranch,
	leadStatus,
	peerStatus,
	replyText,
	requestText,
	stepMark,
	stepTitle,
	stripTag,
	ticketBranches,
	trackRows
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

describe('isMissingBranch', () => {
	it('spots a linked branch local-agent could not find', () => {
		expect(isMissingBranch('no such branch in worker')).toBe(true);
		expect(isMissingBranch('worker is not in the registry')).toBe(true);
		expect(isMissingBranch('no worktree')).toBe(false);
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
	session: null,
	...over
});

const NOW = Date.parse('2026-12-06T17:30:00Z');
const ago = (min: number) => new Date(NOW - min * 60_000).toISOString();
const steps = (states: string[], wait?: Partial<WorkStep>): WorkStep[] =>
	STEP_NAMES.map((name, i) => ({
		name,
		state: states[i],
		count: 1,
		at: ago(1),
		...(states[i] === 'waiting' ? wait : {})
	}));
const DONE = ['done', 'done', 'done', 'done', 'done'];

describe('elapsed', () => {
	it('reads minutes, then hours and minutes', () => {
		expect(elapsed(ago(0), NOW)).toBe('just now');
		expect(elapsed(ago(31), NOW)).toBe('31 min');
		expect(elapsed(ago(125), NOW)).toBe('2 h 5 min');
		expect(elapsed(ago(120), NOW)).toBe('2 h');
	});

	it('leaves out a time it cannot read, or one in the future', () => {
		expect(elapsed('', NOW)).toBe('');
		expect(elapsed('soon', NOW)).toBe('');
		expect(elapsed(ago(-10), NOW)).toBe('');
	});
});

describe('handBack', () => {
	it('cuts numbered steps and keeps what comes before them', () => {
		expect(
			handBack('Dev is behind. 1. On dev, cherry-pick 3f9a1c2. 2. Run terraform apply.')
		).toEqual({
			intro: 'Dev is behind.',
			steps: ['On dev, cherry-pick 3f9a1c2.', 'Run terraform apply.']
		});
	});

	it('reads text without numbers as one step, and nothing as none', () => {
		expect(handBack("PR #78's description needs the new field.")).toEqual({
			intro: '',
			steps: ["PR #78's description needs the new field."]
		});
		expect(handBack('')).toBeNull();
		expect(handBack(undefined)).toBeNull();
	});

	it('does not cut at a number out of order', () => {
		expect(handBack('Use version 2. Then 1. Merge it.')?.steps).toEqual(['Merge it.']);
	});
});

describe('peerStatus', () => {
	it('names what a waiting peer waits on and for how long', () => {
		const p = peer({
			state: 'busy',
			doing: 'waiting on the dev image build',
			steps: steps([...DONE, 'waiting', 'pending'], { on: 'build', since: ago(31) })
		});
		expect(peerStatus(p, NOW)).toEqual({
			tone: 'waiting',
			label: 'Waiting on a build · 31 min',
			text: 'waiting on the dev image build',
			note: ''
		});
	});

	it('puts a question for you first', () => {
		const p = peer({
			state: 'blocked',
			needs: 'Archive or cold?',
			since: ago(19),
			steps: steps(['done', 'done', 'active', 'pending', 'pending', 'pending', 'pending'])
		});
		expect(peerStatus(p, NOW)).toMatchObject({
			tone: 'needs',
			label: 'Needs you · 19 min',
			text: 'Archive or cold?'
		});
	});

	it('counts the steps a reply hands back', () => {
		const p = peer({
			replied: 'DONE: ready',
			ready_for_you: '1. Cherry-pick it. 2. Apply it.',
			steps: steps([...DONE, 'skipped', 'done'])
		});
		expect(peerStatus(p, NOW)).toMatchObject({ tone: 'needs', label: '2 steps for you' });
	});

	it('says how many of a stretch it has answered', () => {
		const p = peer({
			state: 'busy',
			since: ago(6),
			doing: 'running the tests',
			tasks: 2,
			answered: 1
		});
		expect(peerStatus(p, NOW)).toEqual({
			tone: 'working',
			label: 'Working · 6 min',
			text: 'running the tests',
			note: '1 of 2 answered'
		});
		expect(peerStatus({ ...p, answered: 2 }, NOW).note).toBe('');
	});

	it('falls back to the plain state from an older local-agent', () => {
		expect(peerStatus(peer({ replied_at: ago(8) }), NOW)).toMatchObject({
			tone: 'idle',
			label: 'Idle · 8 min'
		});
		expect(peerStatus(peer({ state: 'stopped' }), NOW)).toMatchObject({
			tone: 'idle',
			label: 'Stopped'
		});
		expect(peerStatus(peer({ state: '' }), NOW).label).toBe('State unknown');
	});
});

describe('leadStatus', () => {
	it('maps the lead state to a chip', () => {
		expect(leadStatus('busy')).toEqual({ tone: 'working', label: 'Working' });
		expect(leadStatus('idle')).toEqual({ tone: 'idle', label: 'Idle' });
		expect(leadStatus(null)).toBeNull();
	});
});

describe('steps', () => {
	it('marks the step a blocked peer stopped on as waiting on you', () => {
		const step: WorkStep = { name: 'change', state: 'active', count: 4, at: ago(19) };
		expect(stepMark(step, peer({ state: 'busy' }))).toBe('active');
		expect(stepMark(step, peer({ state: 'blocked', needs: 'Archive or cold?' }))).toBe('needs');
		expect(stepMark({ ...step, state: 'something new' }, peer())).toBe('pending');
	});

	it('says what a waiting step waits on in its title', () => {
		const step: WorkStep = {
			name: 'prove',
			state: 'waiting',
			count: 3,
			at: ago(1),
			on: 'run',
			since: ago(13)
		};
		expect(stepTitle(step, 'waiting')).toBe(
			`prove: waiting on a run since ${exchangeTime(ago(13))} · 3 calls`
		);
		expect(stepTitle({ name: 'reply', state: 'done', count: 1, at: '' }, 'done')).toBe(
			'reply: done · 1 reply'
		);
		expect(stepTitle({ name: 'prove', state: 'skipped', count: 0, at: '' }, 'skipped')).toBe(
			'prove: not needed'
		);
	});
});

describe('trackRows', () => {
	it('lists the peers in order, then repos with tickets and no peer', () => {
		const work = {
			peers: [peer({ repo: 'worker' }), peer({ repo: 'api' })],
			tickets: [
				ticket({ key: 'ENG-1', repo: 'api' }),
				ticket({ key: 'ENG-2', repo: 'web' }),
				ticket({ key: 'ENG-3', repo: 'web' })
			]
		} as Work;
		const rows = trackRows(work);
		expect(rows.map((r) => [r.repo, !!r.peer, r.tickets.map((t) => t.key)])).toEqual([
			['worker', true, []],
			['api', true, ['ENG-1']],
			['web', false, ['ENG-2', 'ENG-3']]
		]);
	});
});

describe('stripTag and exchangeTime', () => {
	it('drops the request tag', () => {
		expect(stripTag('[TASK] Add the export button')).toBe('Add the export button');
		expect(stripTag('[ASK] Is it drained?')).toBe('Is it drained?');
		expect(stripTag('No tag')).toBe('No tag');
	});

	it('shows the whole request and reply when there are, else their first lines', () => {
		const whole = peer({
			asked: '[TASK] Add the export button',
			request: '[TASK] Add the export button\nchain: web-lead\nOne per page.\n',
			replied: 'DONE: added',
			reply: 'DONE: added\nTests: npm test → 12 passed'
		});
		expect(requestText(whole)).toBe('Add the export button\nchain: web-lead\nOne per page.');
		expect(replyText(whole)).toBe('DONE: added\nTests: npm test → 12 passed');
		const lines = peer({ asked: '[ASK] Is it drained?', replied: 'ANSWER: yes' });
		expect([requestText(lines), replyText(lines)]).toEqual(['Is it drained?', 'ANSWER: yes']);
		expect(
			replyText(peer({ asked: '[ASK] Is it drained?', request: '[ASK] Is it drained?' }))
		).toBe('');
	});

	it('leaves out a time it cannot read', () => {
		expect(exchangeTime('')).toBe('');
		expect(exchangeTime('yesterday')).toBe('');
		expect(exchangeTime('2026-12-06T12:00:00Z')).toMatch(/^Dec 6, /);
	});
});
