import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
	age,
	ago,
	allNeeds,
	changedSince,
	checks,
	handoffs,
	hasActionSteps,
	latestTask,
	layerOf,
	needItems,
	nextUnknown,
	needsYou,
	needWord,
	ownerWords,
	parentPath,
	repoHref,
	repoTone,
	stepHref,
	stepStatus,
	workCounts,
	workHref,
	workRepos
} from '$lib/utils/works-view';
import { markSeen, readSeen } from '$lib/utils/works-seen';
import { installMemoryStorage, MemoryStorage } from './fixtures/memory-storage';
import { unrecorded, WORK } from './fixtures/works-command-center';

const NOW = Date.parse('2026-12-01T13:00:00Z');
const step = (id: string) => WORK.steps.find((s) => s.id === id)!;

describe('works view', () => {
	it('ages', () => {
		expect(age('2026-12-01T12:59:40Z', NOW)).toBe('just now');
		expect(age('2026-12-01T13:00:30Z', NOW)).toBe('just now'); // the clock ticks every 15 s, so a little ahead is fine
		expect(age('2026-12-01T12:48:00Z', NOW)).toBe('12 min');
		expect(age('2026-12-01T10:00:00Z', NOW)).toBe('3 h');
		expect(age('2026-11-29T13:00:00Z', NOW)).toBe('2 d');
		expect(age('2026-12-01T14:00:00Z', NOW)).toBe('');
		expect(age('', NOW)).toBe('');
		expect(age('not a date', NOW)).toBe('');
	});

	it('words an age for a sentence', () => {
		expect(ago('2026-12-01T10:00:00Z', NOW)).toBe('3 h ago');
		expect(ago('2026-12-01T12:59:40Z', NOW)).toBe('just now');
		expect(ago('', NOW)).toBe('');
	});

	it('words each state', () => {
		expect(stepStatus(step('s1'))).toEqual({ label: 'Done', tone: 'idle' });
		expect(stepStatus(step('s2'))).toEqual({ label: 'Matched', tone: 'idle' });
		expect(stepStatus(step('s8'))).toEqual({ label: 'Proven', tone: 'idle' });
		expect(stepStatus(step('s7'))).toEqual({ label: 'Not proven yet', tone: 'open' });
		expect(stepStatus(step('s4'))).toEqual({ label: 'Needs you', tone: 'needs' });
		expect(stepStatus(step('s5'))).toEqual({ label: 'Later', tone: 'idle' });
		expect(stepStatus({ ...step('s4'), state: 'approved' })).toEqual({
			label: 'Approved',
			tone: 'waiting'
		});
		expect(stepStatus({ ...step('s7'), kind: 'action' })).toEqual({
			label: 'Next',
			tone: 'idle'
		});
	});

	it('settled without evidence is not confirmed', () => {
		expect(stepStatus(step('s3'))).toEqual({ label: 'Not confirmed', tone: 'open' });
		expect(stepStatus({ ...step('s1'), evidence: '' })).toEqual({
			label: 'Not confirmed',
			tone: 'open'
		});
		expect(stepStatus({ ...step('s8'), evidence: '' })).toEqual({
			label: 'Not proven yet',
			tone: 'open'
		});
	});

	it('names what is asked of you', () => {
		expect(['s6', 's4', 's9', 's5', 's1', 's7', 's2'].map((id) => needWord(step(id)))).toEqual([
			'Decide',
			'Approve',
			'Merge',
			'Send',
			'Do',
			'Check',
			'Confirm'
		]);
	});

	it('unknown words stay neutral and show what was recorded', () => {
		const odd = {
			...step('s4'),
			kind: 'other',
			raw_kind: 'ritual',
			state: 'other',
			raw_state: 'pondering',
			owner_kind: 'other',
			raw_owner: 'team:infra',
			ready: true
		};
		expect(needWord(odd)).toBe('Do');
		expect(stepStatus(odd)).toEqual({ label: 'pondering', tone: 'idle' });
		expect(ownerWords(odd)).toBe('team:infra');
	});

	it('says who owns a step', () => {
		expect(['s1', 's7', 's4', 's10'].map((id) => ownerWords(step(id)))).toEqual([
			'infra agent',
			'lead',
			'you',
			'Sam'
		]);
	});

	it('lists what needs you, oldest first, by scope', () => {
		expect(needsYou(WORK).map((s) => s.id)).toEqual(['s6', 's4']);
		expect(needsYou(WORK, { repo: 'infra' }).map((s) => s.id)).toEqual(['s4']);
		expect(needsYou(WORK, { repo: 'infra', ticket: 'ENG-105' })).toEqual([]);
	});

	it('an approved step no longer needs you', () => {
		const steps = WORK.steps.map((s) => (s.id === 's4' ? { ...s, state: 'approved' } : s));
		expect(needsYou({ ...WORK, steps }).map((s) => s.id)).toEqual(['s6']);
	});

	it('closed Works need nothing', () => {
		const closed = { ...WORK, closed: '2026-12-02' };
		expect(needsYou(closed)).toEqual([]);
		expect(allNeeds([closed])).toEqual([]);
		expect(workCounts(closed, true).needs).toBe(0);
		expect(repoTone(closed, 'infra')).toBe('idle');
	});

	it('turns needs into items with a word and a link', () => {
		expect(allNeeds([WORK]).map((n) => [n.word, n.href])).toEqual([
			['Decide', '/works/ENG-100/collector/ENG-101'],
			['Approve', '/works/ENG-100/infra/ENG-104']
		]);
	});

	it('a blocked agent needs you even with nothing recorded', () => {
		const w = unrecorded();
		w.peers = w.peers.map((p) =>
			p.repo === 'collector'
				? { ...p, state: 'waiting for input', needs: 'Which bucket do I read?' }
				: p
		);
		expect(needItems(w).map((n) => [n.word, n.text, n.href])).toEqual([
			['Answer', 'Which bucket do I read?', '/works/ENG-100/collector']
		]);
		expect(repoTone(w, 'collector')).toBe('needs');
	});

	it('a task handed back to you needs you until steps are recorded', () => {
		const w = unrecorded();
		w.tasks = [{ ...WORK.tasks[0], open: [], ready_for_you: 'Apply the change in dev.' }];
		expect(needItems(w).map((n) => [n.word, n.text, n.at, n.href])).toEqual([
			[
				'Do',
				'Apply the change in dev.',
				'2026-12-01T09:40:00Z',
				'/works/ENG-100/exporter/ENG-102'
			]
		]);
		expect(needItems({ ...WORK, tasks: w.tasks }).map((n) => n.step?.id)).toEqual(['s6', 's4']);
	});

	it('a choice a reply left with you needs you until steps are recorded', () => {
		const w = { ...unrecorded(), tasks: WORK.tasks };
		expect(needItems(w).map((n) => [n.word, n.text, n.at, n.href])).toEqual([
			[
				'Decide',
				'Keep the old reader behind a flag, or delete it? That is your call.',
				'2026-12-01T09:40:00Z',
				'/works/ENG-100/exporter/ENG-102'
			]
		]);
		expect(needItems(WORK).map((n) => n.step?.id)).toEqual(['s6', 's4']);
	});

	it('checks alone do not hide what a task handed back', () => {
		const w = unrecorded();
		w.steps = WORK.steps.filter((s) => s.kind === 'check');
		w.next_known = true;
		w.tasks = [{ ...WORK.tasks[0], ready_for_you: 'Apply the change in dev.' }];
		expect(hasActionSteps(w)).toBe(false);
		expect(needItems(w).map((n) => n.word)).toEqual(['Do', 'Decide']);
		expect(hasActionSteps(WORK)).toBe(true);
	});

	it('a Work with no steps at all has no action steps', () => {
		expect(hasActionSteps(unrecorded())).toBe(false);
	});

	it('says which repo each item belongs to, empty when it belongs to none', () => {
		expect(needItems(WORK).map((n) => n.repo)).toEqual(['collector', 'infra']);
		const peer = unrecorded();
		peer.peers = peer.peers.map((p) =>
			p.repo === 'collector' ? { ...p, needs: 'Which bucket do I read?' } : p
		);
		expect(needItems(peer).map((n) => n.repo)).toEqual(['collector']);
		const task = { ...unrecorded(), tasks: [{ ...WORK.tasks[0], ready_for_you: 'Apply it.' }] };
		expect(needItems(task).map((n) => [n.word, n.repo])).toEqual([
			['Do', 'exporter'],
			['Decide', 'exporter']
		]);
		const lead = {
			...WORK,
			steps: WORK.steps.map((s) => (s.id === 's4' ? { ...s, repo: '' } : s))
		};
		expect(needItems(lead).map((n) => n.repo)).toEqual(['collector', '']);
	});

	it('an agent question carries its age', () => {
		const w = unrecorded();
		w.peers = w.peers.map((p) =>
			p.repo === 'exporter' ? { ...p, needs: 'Which bucket do I read?' } : p
		);
		expect(needItems(w)[0].at).toBe('2026-12-01T12:10:00Z');
	});

	it('orders repos and tones them', () => {
		expect(workRepos(WORK)).toEqual(['collector', 'scheduler', 'infra', 'exporter']);
		expect(workRepos(unrecorded())).toEqual(['collector', 'exporter', 'scheduler', 'infra']);
		expect(
			['collector', 'exporter', 'scheduler', 'infra'].map((r) => repoTone(WORK, r))
		).toEqual(['needs', 'working', 'idle', 'needs']);
	});

	it('a peer waiting on something real is blue', () => {
		const peers = WORK.peers.map((p) =>
			p.repo === 'scheduler'
				? {
						...p,
						state: 'idle',
						routine: [
							{ name: 'prove', state: 'waiting', count: 1, at: '', on: '', since: '' }
						]
					}
				: p
		);
		expect(repoTone({ ...WORK, peers }, 'scheduler')).toBe('waiting');
	});

	it('counts', () => {
		expect(workCounts(WORK, true)).toEqual({
			prsOpen: 3,
			prsMerged: 1,
			ticketsNotStarted: 1,
			checks: 2,
			checksProven: 1,
			needs: 2
		});
		expect(workCounts(WORK, false).ticketsNotStarted).toBe(0); // without the joined view, no branch means unknown
	});

	it('a PR closed without merging is neither open nor merged', () => {
		const tickets = WORK.tickets.map((t) =>
			t.key === 'ENG-101'
				? { ...t, branches: [{ ...t.branches[0], pr: 'PR #41 closed' }] }
				: t
		);
		const c = workCounts({ ...WORK, tickets }, true);
		expect([c.prsOpen, c.prsMerged]).toEqual([2, 1]);
	});

	it('finds hand-offs and checks', () => {
		expect(handoffs(WORK).map((s) => s.id)).toEqual(['s2', 's3']);
		expect(checks(WORK).map((s) => s.id)).toEqual(['s7', 's8']);
	});

	it('links a step to its layer and encodes each part', () => {
		expect(stepHref(WORK, step('s4'))).toBe('/works/ENG-100/infra/ENG-104');
		expect(stepHref(WORK, step('s3'))).toBe('/works/ENG-100/infra');
		expect(stepHref(WORK, step('s7'))).toBe('/works/ENG-100');
		expect(repoHref({ ...WORK, key: 'A B' }, 'x/y', 'T#1')).toBe('/works/A%20B/x%2Fy/T%231');
		expect(workHref({ ...WORK, key: 'A B' })).toBe('/works/A%20B');
	});

	it('knows the layer and the way up', () => {
		expect(layerOf({})).toBe(1);
		expect(layerOf({ key: 'ENG-100', repo: 'infra', ticket: 'ENG-104' })).toBe(4);
		expect(parentPath('/works/ENG-100/infra/ENG-104')).toBe('/works/ENG-100/infra');
		expect(parentPath('/works/ENG-100/')).toBe('/works');
		expect(parentPath('/works')).toBeNull();
	});

	it('counts what changed since you last looked', () => {
		expect(changedSince(WORK, '2026-12-01T11:00:00Z')).toEqual({
			tasks: 1,
			decisions: 1,
			steps: 4
		});
		expect(changedSince(WORK, '')).toEqual({ tasks: 0, decisions: 0, steps: 0 });
	});

	it('says the next steps are unknown only for an open Work with steps to do', () => {
		expect(nextUnknown(WORK)).toBe(false);
		expect(nextUnknown({ ...WORK, next_known: false })).toBe(true);
		expect(nextUnknown({ ...WORK, next_known: false, closed: '2026-12-05' })).toBe(false);
		expect(nextUnknown({ ...unrecorded(), next_known: false })).toBe(false);
		const checksOnly = {
			...WORK,
			next_known: false,
			steps: WORK.steps.filter((s) => s.kind === 'check')
		};
		expect(nextUnknown(checksOnly)).toBe(false);
	});

	it('finds the latest task of a repo by when it was asked, a missing time lowest', () => {
		const [t1, t2] = WORK.tasks;
		const older = { ...t2, id: 'older', asked_at: '2026-12-01T08:00:00Z' };
		const undated = { ...t2, id: 'undated', asked_at: '' };
		expect(latestTask(WORK, 'infra')?.id).toBe('t2');
		expect(latestTask({ ...WORK, tasks: [t2, older, undated] }, 'infra')?.id).toBe('t2');
		expect(latestTask({ ...WORK, tasks: [undated, older] }, 'infra')?.id).toBe('older');
		expect(
			latestTask({ ...WORK, tasks: [undated, { ...undated, id: 'also' }] }, 'infra')?.id
		).toBe('also');
		expect(latestTask({ ...WORK, tasks: [t1, t2] }, 'exporter')?.id).toBe('t1');
		expect(latestTask(WORK, 'collector')).toBeNull();
		expect(latestTask(unrecorded(), 'exporter')).toBeNull();
	});
});

describe('works seen', () => {
	beforeEach(() => {
		installMemoryStorage();
	});
	afterEach(() => {
		vi.restoreAllMocks();
		vi.unstubAllGlobals();
	});

	it('remembers when each Work was last looked at', () => {
		expect(readSeen('ENG-100')).toBe('');
		markSeen('ENG-100', '2026-12-01T11:00:00Z');
		markSeen('ENG-200', '2026-12-02T08:00:00Z');
		expect(readSeen('ENG-100')).toBe('2026-12-01T11:00:00Z');
		expect(JSON.parse(localStorage.getItem('karma:works:seen')!)).toEqual({
			'ENG-100': '2026-12-01T11:00:00Z',
			'ENG-200': '2026-12-02T08:00:00Z'
		});
	});

	it('reads nothing from an entry that is not a map of times', () => {
		localStorage.setItem('karma:works:seen', '[1]');
		expect(readSeen('ENG-100')).toBe('');
		localStorage.setItem('karma:works:seen', '{"ENG-100": 5}');
		expect(readSeen('ENG-100')).toBe('');
		expect(readSeen('constructor')).toBe('');
		localStorage.setItem('karma:works:seen', 'not json');
		expect(readSeen('ENG-100')).toBe('');
	});

	it('swallows storage errors', () => {
		vi.spyOn(MemoryStorage.prototype, 'getItem').mockImplementation(() => {
			throw new Error('blocked');
		});
		expect(readSeen('ENG-100')).toBe('');
		expect(() => markSeen('ENG-100', '2026-12-01T11:00:00Z')).not.toThrow();
		vi.spyOn(MemoryStorage.prototype, 'setItem').mockImplementation(() => {
			throw new Error('full');
		});
		expect(() => markSeen('ENG-100', '2026-12-01T11:00:00Z')).not.toThrow();
	});
});
