import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Work } from '$lib/api-types';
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
	leadName,
	needItems,
	nextUnknown,
	needsYou,
	needWord,
	ownerWords,
	parentPath,
	repoHref,
	peerState,
	repoState,
	repoTone,
	stepHref,
	stepStatus,
	workChip,
	workCounts,
	workHref,
	workRepos
} from '$lib/utils/works-view';
import { markSeen, readSeen } from '$lib/utils/works-seen';
import { installMemoryStorage, MemoryStorage } from './fixtures/memory-storage';
import { IDS, ONE_REPO, UNNAMED_LEAD } from './fixtures/works-chain';
import { unrecorded, WORK } from './fixtures/works-command-center';

const NOW = Date.parse('2026-12-01T13:00:00Z');
const step = (id: string) => WORK.steps.find((s) => s.id === id)!;

describe('leadName', () => {
	it("the recorded lead, else the leading session's name, else the first 8 of lead_session, else empty", () => {
		expect(leadName(WORK)).toBe('export-lead');
		expect(leadName({ ...ONE_REPO, lead: '' })).toBe('sched-night');
		expect(UNNAMED_LEAD.lead_session).toBe(IDS.schedNight);
		expect(leadName(UNNAMED_LEAD)).toBe(IDS.schedNight.slice(0, 8));
		expect(leadName({ ...UNNAMED_LEAD, lead_session: '' })).toBe('');
		expect(leadName({ ...UNNAMED_LEAD, sessions: [], lead_session: '' })).toBe('');
	});
});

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
		expect(needItems(w).map((n) => [n.word, n.text, n.at, n.href, n.from])).toEqual([
			[
				'Handed back',
				'Apply the change in dev.',
				'2026-12-01T09:40:00Z',
				'/works/ENG-100/exporter/ENG-102',
				'reply'
			]
		]);
		expect(needItems({ ...WORK, tasks: w.tasks }).map((n) => n.step?.id)).toEqual(['s6', 's4']);
	});

	it('a choice a reply left with you needs you until steps are recorded', () => {
		const w = { ...unrecorded(), tasks: WORK.tasks };
		expect(needItems(w).map((n) => [n.word, n.text, n.at, n.href, n.from])).toEqual([
			[
				'Left to you',
				'Keep the old reader behind a flag, or delete it? That is your call.',
				'2026-12-01T09:40:00Z',
				'/works/ENG-100/exporter/ENG-102',
				'reply'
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
		expect(needItems(w).map((n) => n.word)).toEqual(['Handed back', 'Left to you']);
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
			['Handed back', 'exporter'],
			['Left to you', 'exporter']
		]);
		const lead = {
			...WORK,
			steps: WORK.steps.map((s) => (s.id === 's4' ? { ...s, repo: '' } : s))
		};
		expect(needItems(lead).map((n) => n.repo)).toEqual(['collector', '']);
	});

	it('says where each item came from, and its ticket', () => {
		const peer = { ...unrecorded(), tasks: WORK.tasks };
		peer.peers = peer.peers.map((p) =>
			p.repo === 'collector' ? { ...p, needs: 'Which bucket do I read?' } : p
		);
		expect(needItems(peer).map((n) => [n.word, n.from, n.ticket])).toEqual([
			['Answer', 'agent', ''],
			['Left to you', 'reply', 'ENG-102']
		]);
		expect(needItems(WORK).map((n) => [n.word, n.from, n.ticket])).toEqual([
			['Decide', 'step', 'ENG-101'],
			['Approve', 'step', 'ENG-104']
		]);
	});

	it('links an agent question with no repo to its Work', () => {
		const w = unrecorded();
		w.peers = [{ ...w.peers[0], repo: '', needs: 'Which bucket?' }];
		expect(needItems(w).map((n) => n.href)).toEqual(['/works/ENG-100']);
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

	it('also names the repos that only a step or a task names, once each', () => {
		const steps = [
			...WORK.steps,
			{ ...step('s2'), id: 's11', repo: 'billing', to_repo: 'search' },
			{ ...step('s1'), id: 's12', repo: 'billing', to_repo: '' }
		];
		const tasks = [...WORK.tasks, { ...WORK.tasks[1], id: 't3', repo: 'mailer' }];
		expect(workRepos({ ...WORK, steps, tasks })).toEqual([
			'collector',
			'scheduler',
			'infra',
			'exporter',
			'billing',
			'search',
			'mailer'
		]);
	});

	it('counts', () => {
		expect(workCounts(WORK, true)).toEqual({
			prsOpen: 3,
			prsMerged: 1,
			ticketsNoBranch: 1,
			checks: 2,
			checksProven: 1,
			needs: 2
		});
		expect(workCounts(WORK, false).ticketsNoBranch).toBe(0); // without the joined view, no branch means unknown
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

describe("works view: one rule for the Work's chip", () => {
	const idle = WORK.peers.map((p) => ({ ...p, state: 'idle', needs: '' }));
	const handBack = { ...WORK.tasks[0], ready_for_you: 'Apply the change in dev.', open: [] };

	it('chip order: Closed, needs you, Working for a busy agent, Lead busy, Next steps unknown, Idle', () => {
		const busyLead = { ...WORK, lead_busy: true, next_known: false };
		expect(workChip({ ...busyLead, closed: '2026-12-02' })).toEqual({
			tone: 'idle',
			label: 'Closed'
		});
		expect(workChip(busyLead)).toEqual({ tone: 'needs', label: '2 need you' });
		const oneNeed = { ...busyLead, steps: WORK.steps.filter((s) => s.id !== 's6') };
		expect(workChip(oneNeed)).toEqual({ tone: 'needs', label: '1 needs you' });

		const noNeeds = { ...busyLead, steps: [step('s1')] };
		expect(workChip(noNeeds)).toEqual({ tone: 'working', label: 'Working' });
		const noBusyAgent = { ...noNeeds, peers: WORK.peers.map((p) => ({ ...p, state: 'idle' })) };
		expect(workChip(noBusyAgent)).toEqual({ tone: 'working', label: 'Lead busy' });
		expect(workChip({ ...noBusyAgent, lead_busy: false })).toEqual({
			tone: 'open',
			label: 'Next steps unknown'
		});
		expect(workChip({ ...noBusyAgent, lead_busy: false, next_known: true })).toEqual({
			tone: 'idle',
			label: 'Idle'
		});
	});

	it('a busy lead with no agents reads Lead busy, not Working', () => {
		const w: Work = { ...unrecorded(), peers: [], lead_busy: true };
		expect(workChip(w)).toEqual({ tone: 'working', label: 'Lead busy' });
		expect(workChip({ ...w, lead_busy: false })).toEqual({ tone: 'idle', label: 'Idle' });
	});

	it('a busy lead with a waiting hand-back reads needs you', () => {
		const w: Work = { ...unrecorded(), peers: idle, tasks: [handBack], lead_busy: true };
		expect(workChip(w)).toEqual({ tone: 'needs', label: '1 needs you' });
	});

	it('a hand-back item carries its task', () => {
		const left = { ...WORK.tasks[0], open: ['Keep the old reader, or delete it?'] };
		const w: Work = { ...unrecorded(), tasks: [handBack, { ...left, repo: 'infra' }] };
		const items = needItems(w);
		expect(items.map((n) => n.word)).toEqual(['Handed back', 'Left to you']);
		expect(items[0].task).toBe(w.tasks[0]);
		expect(items[1].task).toBe(w.tasks[1]);
		expect(needItems(WORK).map((n) => n.task)).toEqual([undefined, undefined]);
	});

	it('a hand-back whose task has proofs is still listed', () => {
		const proofs = [
			{
				names: 'abc1234',
				branch: 'main',
				at: '2026-12-01T10:00:00Z',
				who: '',
				way: 'output',
				session: '',
				raw_way: ''
			}
		];
		const plain: Work = { ...unrecorded(), tasks: [handBack] };
		const proven: Work = { ...unrecorded(), tasks: [{ ...handBack, proofs }] };
		const shape = (w: Work) => needItems(w).map((n) => [n.word, n.text, n.href]);
		expect(shape(proven)).toEqual([
			['Handed back', 'Apply the change in dev.', '/works/ENG-100/exporter/ENG-102']
		]);
		expect(shape(proven)).toEqual(shape(plain));
		expect(workCounts(proven, true).needs).toBe(1);
	});
});

describe('works view: one rule for a repo state', () => {
	const withPeer = (repo: string, over: Partial<(typeof WORK.peers)[number]>) => ({
		...WORK,
		peers: WORK.peers.map((p) => (p.repo === repo ? { ...p, ...over } : p))
	});
	const waiting = [{ name: 'prove', state: 'waiting', count: 1, at: '', on: '', since: '' }];

	it('reads a closed Work as closed before anything else', () => {
		expect(repoState({ ...WORK, closed: '2026-12-02' }, 'collector')).toEqual({
			tone: 'idle',
			label: 'Closed'
		});
	});
	it('says a repo with something for you needs you', () => {
		expect(repoState(WORK, 'collector')).toEqual({ tone: 'needs', label: 'Needs you' });
		const blocked = withPeer('scheduler', { state: 'blocked', needs: 'Which bucket?' });
		expect(repoState(blocked, 'scheduler')).toEqual({ tone: 'needs', label: 'Needs you' });
	});
	it('says a busy agent is working', () => {
		expect(repoState(WORK, 'exporter')).toEqual({ tone: 'working', label: 'Working' });
	});
	it('says an agent whose routine waits is waiting', () => {
		const w = withPeer('scheduler', { state: 'idle', routine: waiting });
		expect(repoState(w, 'scheduler')).toEqual({ tone: 'waiting', label: 'Waiting' });
	});
	it('says an idle agent is idle', () => {
		const w = withPeer('scheduler', { state: 'idle' });
		expect(repoState(w, 'scheduler')).toEqual({ tone: 'idle', label: 'Idle' });
	});
	it("gives any other state the agent's own word", () => {
		expect(repoState(WORK, 'scheduler')).toEqual({ tone: 'idle', label: 'Stopped' });
		const unknown = withPeer('scheduler', { state: 'state unknown' });
		expect(repoState(unknown, 'scheduler')).toEqual({ tone: 'idle', label: 'State unknown' });
		const empty = withPeer('scheduler', { state: '' });
		expect(repoState(empty, 'scheduler')).toEqual({ tone: 'idle', label: 'State unknown' });
	});
	it('says a repo with no agent has none', () => {
		const w = { ...WORK, peers: WORK.peers.filter((p) => p.repo !== 'scheduler') };
		expect(repoState(w, 'scheduler')).toEqual({ tone: 'idle', label: 'No agent' });
	});
	it('gives repoTone the same tone', () => {
		for (const repo of ['collector', 'exporter', 'scheduler', 'infra']) {
			expect(repoTone(WORK, repo)).toBe(repoState(WORK, repo).tone);
		}
	});
});

describe("works view: one rule for an agent's own state", () => {
	const peer = (repo: string) => WORK.peers.find((p) => p.repo === repo)!;
	const waiting = [{ name: 'prove', state: 'waiting', count: 1, at: '', on: '', since: '' }];

	it('reads every agent of a closed Work as closed', () => {
		const closed = { ...WORK, closed: '2026-12-02' };
		expect(peerState(closed, { ...peer('exporter'), needs: 'Which bucket?' })).toEqual({
			tone: 'idle',
			label: 'Closed'
		});
	});
	it('says an agent needs you only when it asks something', () => {
		expect(peerState(WORK, { ...peer('infra'), needs: 'Which bucket?' })).toEqual({
			tone: 'needs',
			label: 'Needs you'
		});
		expect(peerState(WORK, peer('infra'))).toEqual({ tone: 'idle', label: 'Idle' });
	});
	it('says a busy agent is working', () => {
		expect(peerState(WORK, peer('exporter'))).toEqual({ tone: 'working', label: 'Working' });
	});
	it('says an agent whose routine waits is waiting', () => {
		expect(peerState(WORK, { ...peer('infra'), routine: waiting })).toEqual({
			tone: 'waiting',
			label: 'Waiting'
		});
	});
	it('says an idle agent is idle', () => {
		expect(peerState(WORK, peer('collector'))).toEqual({ tone: 'idle', label: 'Idle' });
	});
	it("gives any other state the agent's own word", () => {
		expect(peerState(WORK, peer('scheduler'))).toEqual({ tone: 'idle', label: 'Stopped' });
		expect(peerState(WORK, { ...peer('scheduler'), state: 'state unknown' })).toEqual({
			tone: 'idle',
			label: 'State unknown'
		});
		expect(peerState(WORK, { ...peer('scheduler'), state: '' })).toEqual({
			tone: 'idle',
			label: 'State unknown'
		});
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
