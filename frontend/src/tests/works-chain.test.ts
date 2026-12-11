import { describe, expect, it } from 'vitest';
import type {
	TaskProof,
	Work,
	WorkCommit,
	WorkStage,
	WorkStepRec,
	WorkTicket
} from '$lib/api-types';
import {
	COLUMN_LABEL,
	STAGE_LABEL,
	STAGES,
	boxPlan,
	credit,
	feedLines,
	foundWords,
	isOneRepo,
	lastCommit,
	nextStep,
	notStartedWord,
	proofLine,
	proofLines,
	railNoted,
	railStops,
	railText,
	repoWorkers,
	sessionLetter,
	stageDate,
	ticketColumn,
	ticketParts
} from '$lib/utils/works-chain';
import { IDS, KEPT, NOT_READ, OLDER, ONE_REPO, manyTickets } from './fixtures/works-chain';

const ticketOf = (work: Work, key: string): WorkTicket => {
	const found = work.tickets.find((t) => t.key === key);
	if (!found) throw new Error(`no ticket ${key}`);
	return found;
};

const commitOf = (work: Work, id: string): WorkCommit => {
	const found = work.tickets.flatMap((t) => t.commits).find((c) => c.id === id);
	if (!found) throw new Error(`no commit ${id}`);
	return found;
};

const stage = (name: string, at: string, over: Partial<WorkStage> = {}): WorkStage => ({
	stage: name,
	at,
	at_kind: 'reached',
	lost: false,
	...over
});

const step = (over: Partial<WorkStepRec>): WorkStepRec => ({
	...KEPT.steps[0],
	...over
});

const noon = (n: number) => `2026-12-${String(n).padStart(2, '0')}T12:00:00Z`;

/** The date a time reads as, worked out from local time so no test depends on the machine's zone */
const day = (iso: string) => `Dec ${new Date(iso).getDate()}`;

describe('labels', () => {
	it('names the four stages and the two extra columns in words', () => {
		expect(STAGES).toEqual(['branch', 'pr', 'dev', 'main']);
		expect(STAGE_LABEL).toEqual({ branch: 'branch', pr: 'PR', dev: 'on dev', main: 'on main' });
		expect(COLUMN_LABEL).toEqual({
			none: 'not started',
			branch: 'branch',
			pr: 'PR',
			dev: 'on dev',
			main: 'on main',
			unread: 'not read'
		});
	});
});

describe('ticketColumn', () => {
	it('puts a ticket in the column the record gives', () => {
		expect(ticketColumn(KEPT, ticketOf(KEPT, 'ENG-103'))).toBe('dev');
		expect(ticketColumn(KEPT, ticketOf(KEPT, 'ENG-101'))).toBe('main');
		expect(ticketColumn(KEPT, ticketOf(KEPT, 'ENG-104'))).toBe('branch');
	});

	it('puts a ticket with no stage in "none"', () => {
		const idle = { ...ticketOf(KEPT, 'ENG-104'), reached: '', stages: [], branches: [] };
		expect(ticketColumn(KEPT, idle)).toBe('none');
	});

	it('has no column when the Work was not read; unread for an unread ticket', () => {
		for (const t of NOT_READ.tickets) expect(ticketColumn(NOT_READ, t)).toBeNull();
		expect(ticketColumn(OLDER, ticketOf(OLDER, 'ENG-123'))).toBe('unread');
	});

	it('read none is authoritative whatever else the Work carries', () => {
		const work: Work = { ...KEPT, read: 'none' };
		expect(ticketColumn(work, ticketOf(work, 'ENG-103'))).toBeNull();
		expect(ticketColumn(work, { ...ticketOf(work, 'ENG-103'), unread: true })).toBeNull();
	});
});

describe('notStartedWord', () => {
	it('says "no branch" when the ticket has no live branch and "branch, no commits" when it has one', () => {
		expect(notStartedWord({ ...ticketOf(KEPT, 'ENG-104'), branches: [] })).toBe('no branch');
		expect(notStartedWord({ ...ticketOf(KEPT, 'ENG-104'), commits: [] })).toBe(
			'branch, no commits'
		);
	});

	it('a ticket with only a history branch is not started with "no branch"', () => {
		const onlyHistory = { ...ticketOf(KEPT, 'ENG-104'), branches: [] };
		expect(onlyHistory.kept_branches.map((b) => b.mark)).toEqual(['history']);
		expect(notStartedWord(onlyHistory)).toBe('no branch');
	});
});

describe('railStops', () => {
	it('always gives four stops in stage order', () => {
		expect(railStops([]).map((s) => s.stage)).toEqual([...STAGES]);
		expect(railStops([]).map((s) => s.label)).toEqual(['branch', 'PR', 'on dev', 'on main']);
	});

	it('fills a stage that is recorded and not lost, with its date', () => {
		const stops = railStops([stage('branch', noon(3)), stage('pr', noon(4))]);
		expect(stops.map((s) => s.state)).toEqual(['filled', 'filled', 'empty', 'empty']);
		expect(stops.map((s) => s.date)).toEqual([day(noon(3)), day(noon(4)), '', '']);
		expect(stops.map((s) => s.note)).toEqual(['', '', '', '']);
	});

	it('marks a stage that is no longer on its delivery branch as lost, with the words', () => {
		const stops = railStops([
			stage('branch', noon(3)),
			stage('pr', noon(4)),
			stage('dev', noon(6), { lost: true }),
			stage('main', noon(7), { lost: true })
		]);
		expect(stops.map((s) => s.state)).toEqual(['filled', 'filled', 'lost', 'lost']);
		expect(stops[2].note).toBe('no longer on dev');
		expect(stops[3].note).toBe('no longer on main');
	});

	it('leaves a stage that is absent before a later filled one hollow and "not recorded"', () => {
		const stops = railStops(ticketOf(KEPT, 'ENG-103').stages);
		expect(stops.map((s) => s.state)).toEqual(['filled', 'hollow', 'filled', 'empty']);
		expect(stops[1].note).toBe('not recorded');
		expect(stops[1].date).toBe('');
		expect(stops[3].note).toBe('');
	});

	it('does not count a lost stage as the later stop that makes an earlier gap hollow', () => {
		const stops = railStops([stage('branch', noon(3)), stage('dev', noon(6), { lost: true })]);
		expect(stops.map((s) => s.state)).toEqual(['filled', 'empty', 'lost', 'empty']);
	});

	it('marks the last filled stop as the furthest, and no other', () => {
		const stops = railStops(ticketOf(KEPT, 'ENG-102').stages);
		expect(stops.map((s) => s.state)).toEqual(['filled', 'filled', 'lost', 'empty']);
		expect(stops.map((s) => s.furthest)).toEqual([false, true, false, false]);
		expect(railStops([]).some((s) => s.furthest)).toBe(false);
	});

	it('gives first seen and latest commit their notes', () => {
		const first = railStops(ticketOf(KEPT, 'ENG-104').stages);
		expect(first[0]).toMatchObject({ state: 'filled', note: 'first seen', date: day(noon(7)) });
		const latest = railStops([stage('dev', noon(6), { at_kind: 'latest_commit' })]);
		expect(latest[2]).toMatchObject({
			state: 'filled',
			note: 'latest commit',
			date: day(noon(6))
		});
	});

	it('older output: only the furthest stop is filled, the ones before it are not recorded', () => {
		const stops = railStops(ticketOf(OLDER, 'ENG-122').stages);
		expect(stops.map((s) => s.state)).toEqual(['hollow', 'hollow', 'filled', 'empty']);
		expect(stops.map((s) => s.note)).toEqual([
			'not recorded',
			'not recorded',
			'latest commit',
			''
		]);
		expect(stops[2].furthest).toBe(true);
	});

	it('a stop with an empty or unreadable time has no date, and no text reads NaN', () => {
		const stops = railStops([stage('branch', ''), stage('pr', 'not a time')]);
		expect(stops.map((s) => s.state)).toEqual(['filled', 'filled', 'empty', 'empty']);
		expect(stops.map((s) => s.date)).toEqual(['', '', '', '']);
		const text = railText(stops);
		expect(text).not.toMatch(/NaN|undefined|Invalid/);
		expect(text).toBe('branch reached; PR reached; on dev not reached; on main not reached');
	});
});

describe('railText', () => {
	it('reads the whole rail in words', () => {
		const stops = railStops([stage('branch', noon(3)), stage('dev', noon(6))]);
		expect(railText(stops)).toBe(
			`branch reached ${day(noon(3))}; PR not recorded; on dev reached ${day(noon(6))}; on main not reached`
		);
	});

	it('says first seen, latest commit and no longer on in words', () => {
		expect(railText(railStops(ticketOf(KEPT, 'ENG-104').stages))).toBe(
			`branch first seen ${day(noon(7))}; PR not reached; on dev not reached; on main not reached`
		);
		expect(railText(railStops(ticketOf(OLDER, 'ENG-122').stages))).toBe(
			`branch not recorded; PR not recorded; on dev latest commit ${day('2026-12-06T09:00:00Z')}; on main not reached`
		);
		expect(railText(railStops(ticketOf(KEPT, 'ENG-102').stages))).toBe(
			`branch reached ${day(noon(3))}; PR reached ${day(noon(4))}; on dev reached ${day(noon(6))}, no longer on dev; on main not reached`
		);
	});
});

describe('stageDate', () => {
	it('writes the month and day in local time', () => {
		expect(stageDate(noon(6))).toBe(day(noon(6)));
		expect(stageDate('2026-12-15T09:30:00.000Z')).toBe(day('2026-12-15T09:30:00.000Z'));
		expect(stageDate(noon(6))).toMatch(/^Dec \d{1,2}$/);
	});

	it('is empty for a missing or unreadable time', () => {
		expect(stageDate('')).toBe('');
		expect(stageDate('soon')).toBe('');
	});
});

describe('sessionLetter', () => {
	it('letters sessions by their place', () => {
		expect(sessionLetter(0)).toBe('A');
		expect(sessionLetter(1)).toBe('B');
		expect(sessionLetter(25)).toBe('Z');
		expect(sessionLetter(26)).toBe('AA');
		expect(sessionLetter(27)).toBe('AB');
	});
});

describe('credit', () => {
	const base = { who: 'eng-100-exporter' };

	it('says "no session found" for way none and for a commit with no session id', () => {
		for (const way of ['none', 'output']) {
			const c = credit(KEPT, { ...base, way, session: '' });
			expect(c).toEqual({
				mark: 'dashed',
				letter: '',
				words: 'no session found',
				name: '',
				session: null
			});
		}
		expect(credit(KEPT, { ...base, way: 'none', session: IDS.exporter }).mark).toBe('dashed');
	});

	it('way none is the dashed mark with no letter and no session, whatever session the commit names', () => {
		for (const session of [IDS.exporter, IDS.lead, IDS.stranger, '']) {
			expect(credit(KEPT, { ...base, way: 'none', session })).toEqual({
				mark: 'dashed',
				letter: '',
				words: 'no session found',
				name: '',
				session: null
			});
		}
	});

	it('rings a credit by timing with the name and "by timing"', () => {
		const c = credit(KEPT, { who: 'export-lead', way: 'timing', session: IDS.lead });
		expect(c).toMatchObject({ mark: 'ring', letter: 'A', words: 'export-lead · by timing' });
		expect(c.session?.id).toBe(IDS.lead);
	});

	it('dashes a session the kept Work does not list, with the first 8 characters of its id', () => {
		const c = credit(KEPT, { who: '', way: 'output', session: IDS.stranger });
		expect(c).toEqual({
			mark: 'dashed',
			letter: '',
			words: "99999999 · not in this Work's list",
			name: '',
			session: null
		});
	});

	it('rings a way the record did not name, with its own word', () => {
		const c = credit(KEPT, {
			who: 'sam-spare',
			way: 'other',
			raw_way: 'pairing',
			session: IDS.spare
		});
		expect(c).toMatchObject({ mark: 'ring', letter: 'E', words: 'sam-spare · pairing' });
	});

	it('is solid for output, with the name and the letter of its place in the list', () => {
		const lead = credit(KEPT, { who: 'export-lead', way: 'output', session: IDS.lead });
		expect(lead).toMatchObject({ mark: 'solid', letter: 'A', words: 'export-lead' });
		const exporter = credit(KEPT, {
			who: 'eng-100-exporter',
			way: 'moment',
			session: IDS.exporter
		});
		expect(exporter).toMatchObject({ mark: 'solid', letter: 'C', words: 'eng-100-exporter' });
		expect(exporter.session?.name).toBe('eng-100-exporter');
	});

	it('checks timing before "not in this Work\'s list"', () => {
		const c = credit(KEPT, { who: 'ghost', way: 'timing', session: IDS.stranger });
		expect(c).toMatchObject({ mark: 'ring', letter: '', words: 'ghost · by timing' });
	});

	it('older: a timing credit keeps its name and never reads "not in this Work\'s list"', () => {
		expect(OLDER.sessions).toEqual([]);
		const c = credit(OLDER, { who: 'report-lead', way: 'timing', session: IDS.reportLead });
		expect(c).toEqual({
			mark: 'ring',
			letter: '',
			words: 'report-lead · by timing',
			name: 'report-lead',
			session: null
		});
		const named = credit(OLDER, { who: 'report-lead', way: 'output', session: IDS.reportLead });
		expect(named.words).toBe('report-lead');
		expect(named.words).not.toMatch(/not in this Work/);
	});

	it('every credit of the older fixture has a name and no "not in this Work\'s list"', () => {
		for (const c of OLDER.tickets.flatMap((t) => t.commits)) {
			expect(credit(OLDER, c).words).not.toMatch(/not in this Work/);
		}
	});

	it('names the session alone, apart from the qualifier in the words', () => {
		const output = credit(KEPT, { who: 'export-lead', way: 'output', session: IDS.lead });
		expect(output).toMatchObject({ name: 'export-lead', words: 'export-lead' });
		const timing = credit(KEPT, { who: 'export-lead', way: 'timing', session: IDS.lead });
		expect(timing).toMatchObject({ name: 'export-lead', words: 'export-lead · by timing' });
		const other = credit(KEPT, {
			who: 'sam-spare',
			way: 'other',
			raw_way: 'pairing',
			session: IDS.spare
		});
		expect(other).toMatchObject({ name: 'sam-spare', words: 'sam-spare · pairing' });
		// the name falls back the way the words do: the session's own, then the id's first 8
		expect(credit(KEPT, { who: '', way: 'output', session: IDS.lead }).name).toBe(
			'export-lead'
		);
		expect(credit(OLDER, { who: '', way: 'timing', session: IDS.reportLead }).name).toBe(
			IDS.reportLead.slice(0, 8)
		);
	});

	it('names no one when the words name no one', () => {
		expect(credit(KEPT, { ...base, way: 'none', session: '' }).name).toBe('');
		expect(credit(KEPT, { ...base, way: 'none', session: IDS.exporter }).name).toBe('');
		expect(credit(KEPT, { who: '', way: 'output', session: IDS.stranger }).name).toBe('');
	});

	it('always starts its words with its name', () => {
		for (const c of KEPT.tickets.flatMap((t) => t.commits)) {
			const { words, name } = credit(KEPT, c);
			expect(words.startsWith(name)).toBe(true);
		}
	});

	it('reads the fixture commits the way the brief says', () => {
		const words = Object.fromEntries(
			KEPT.tickets
				.flatMap((t) => t.commits)
				.map((c) => [c.sha[0] + c.ticket, credit(KEPT, c)])
		);
		expect(words['3ENG-103']).toMatchObject({ mark: 'dashed', words: 'no session found' });
		expect(words['2ENG-103']).toMatchObject({ mark: 'ring', words: 'export-lead · by timing' });
		expect(words['4ENG-103']).toMatchObject({ mark: 'ring', words: 'sam-spare · pairing' });
		expect(words['8ENG-104']).toMatchObject({ mark: 'dashed', letter: '' });
		expect(words['1ENG-103']).toMatchObject({ mark: 'solid', words: 'export-lead' });
	});
});

const proofOf = (over: Partial<TaskProof> = {}): TaskProof => ({
	names: 'a1a1a1a',
	branch: 'dev',
	at: noon(6),
	who: 'eng-100-exporter',
	way: 'output',
	session: IDS.exporter,
	raw_way: '',
	...over
});

describe("a proof's credit", () => {
	const UNNAMED = 'cccccccc-cccc-4ccc-8ccc-cccccccccccc';
	const withUnnamed: Work = {
		...KEPT,
		sessions: [...KEPT.sessions, { ...KEPT.sessions[2], id: UNNAMED, name: '', ref: null }]
	};

	it('a proof credited to a listed session with no name reads its id, as the commit does', () => {
		const proof = proofOf({ who: '', session: UNNAMED });
		expect(proofLine(withUnnamed, proof)).toBe(
			`commit a1a1a1a is on dev · cccccccc · ${day(noon(6))}`
		);
		expect(credit(withUnnamed, proof).words).toBe('cccccccc');
	});

	it('a proof by a session not in the Work\'s list reads its id and "not in this Work\'s list"', () => {
		expect(proofLine(KEPT, proofOf({ who: '', session: IDS.stranger }))).toBe(
			`commit a1a1a1a is on dev · 99999999 · not in this Work's list · ${day(noon(6))}`
		);
	});

	it('a proof with a way the record words its own way reads the name and that word', () => {
		const paired = proofOf({
			who: 'sam-spare',
			session: IDS.spare,
			way: 'other',
			raw_way: 'pairing'
		});
		expect(proofLine(KEPT, paired)).toBe(
			`commit a1a1a1a is on dev · sam-spare · pairing · ${day(noon(6))}`
		);
	});

	it('for every way, a proof words its credit as credit() words a commit with the same four fields', () => {
		const credited: [string, string][] = [
			['eng-100-exporter', IDS.exporter],
			['', UNNAMED],
			['', IDS.stranger],
			['report-lead', IDS.reportLead],
			['', '']
		];
		for (const work of [withUnnamed, OLDER]) {
			for (const way of ['output', 'moment', 'timing', 'none', 'other']) {
				for (const [who, session] of credited) {
					const raw_way = way === 'other' ? 'pairing' : '';
					const words = credit(work, { way, raw_way, who, session }).words;
					expect(proofLine(work, proofOf({ way, raw_way, who, session }))).toBe(
						`commit a1a1a1a is on dev · ${words} · ${day(noon(6))}`
					);
				}
			}
		}
	});
});

describe('proofLine', () => {
	const proof = proofOf();

	it('reads the id, the branch, how it is credited and the date', () => {
		expect(proofLine(KEPT, proof)).toBe(
			`commit a1a1a1a is on dev · eng-100-exporter · ${day(noon(6))}`
		);
		expect(proofLine(KEPT, { ...proof, way: 'timing' })).toBe(
			`commit a1a1a1a is on dev · eng-100-exporter · by timing · ${day(noon(6))}`
		);
	});

	it('cuts the id the hand-back wrote to 7 characters', () => {
		expect(proofLine(KEPT, { ...proof, names: 'a1a1a1a9c8d7e6' })).toMatch(
			/^commit a1a1a1a is on /
		);
		expect(proofLine(KEPT, { ...proof, names: 'a1a1' })).toMatch(/^commit a1a1 is on /);
	});

	it('is empty when the branch or the id is empty or only spaces', () => {
		for (const over of [
			{ branch: '' },
			{ branch: '   ' },
			{ names: '' },
			{ names: '  \t' },
			{ names: '', branch: '' }
		]) {
			expect(proofLine(KEPT, { ...proof, ...over })).toBe('');
		}
	});

	it('leaves the date out when the time is missing or unreadable', () => {
		expect(proofLine(KEPT, { ...proof, at: '' })).toBe(
			'commit a1a1a1a is on dev · eng-100-exporter'
		);
		expect(proofLine(KEPT, { ...proof, at: 'soon', who: '', session: '' })).toBe(
			'commit a1a1a1a is on dev · no session found'
		);
	});
});

describe('proofLines', () => {
	const proof = proofOf();

	it('is one line per proof that can be shown, in order', () => {
		const second = { ...proof, names: 'b2b2b2b', branch: 'main' };
		expect(proofLines(KEPT, [proof, second])).toEqual([
			proofLine(KEPT, proof),
			proofLine(KEPT, second)
		]);
		expect(proofLines(KEPT, [])).toEqual([]);
	});

	it('leaves out a proof with no branch or no id, and keeps the rest', () => {
		const lines = proofLines(KEPT, [{ ...proof, branch: '' }, proof, { ...proof, names: ' ' }]);
		expect(lines).toEqual([proofLine(KEPT, proof)]);
		expect(
			proofLines(KEPT, [
				{ ...proof, branch: ' ' },
				{ ...proof, names: '' }
			])
		).toEqual([]);
	});
});

describe('foundWords', () => {
	const commit = (found: string, raw_found = ''): WorkCommit => ({
		...KEPT.tickets[0].commits[0],
		found,
		raw_found
	});

	it('says nothing for a commit that is here, and names where the others went', () => {
		expect(foundWords(commit('here'))).toBe('');
		expect(foundWords(commit('rewritten'))).toBe('rewritten');
		expect(foundWords(commit('gone'))).toBe('gone with its branch');
		expect(foundWords(commit('other', 'stashed'))).toBe('stashed');
		expect(foundWords(commit('other'))).toBe('');
	});
});

describe('lastCommit', () => {
	it('is the first commit of the ticket, or null', () => {
		const t = ticketOf(KEPT, 'ENG-102');
		expect(lastCommit(t)).toBe(t.commits[0]);
		expect(lastCommit(ticketOf(NOT_READ, 'ENG-102'))).toBeNull();
	});
});

describe('isOneRepo', () => {
	it('is true for a Work with one repo only', () => {
		expect(isOneRepo(ONE_REPO)).toBe(true);
		expect(isOneRepo(KEPT)).toBe(false);
	});
});

describe('nextStep', () => {
	it('is the first ready step of the repo and ticket in record order', () => {
		expect(nextStep(KEPT, 'exporter', 'ENG-102')?.id).toBe('s1');
	});

	it('with two ready steps for the same repo and ticket, takes the earlier one in record order', () => {
		const ready = { repo: 'exporter', ticket: 'ENG-102', kind: 'action', ready: true };
		const work: Work = {
			...KEPT,
			steps: [step({ id: 'first', ...ready }), step({ id: 'second', ...ready })]
		};
		expect(nextStep(work, 'exporter', 'ENG-102')?.id).toBe('first');
		const reversed: Work = { ...work, steps: [...work.steps].reverse() };
		expect(nextStep(reversed, 'exporter', 'ENG-102')?.id).toBe('second');
	});

	it('a repo with no ticket takes the ready step that names no ticket', () => {
		expect(nextStep(KEPT, 'infra')?.id).toBe('s2');
	});

	it('a ticket does not take a repo-level step as its next', () => {
		const work: Work = {
			...KEPT,
			steps: [
				step({
					id: 'r',
					kind: 'action',
					repo: 'exporter',
					ticket: '',
					ready: true,
					state: 'proposed'
				})
			]
		};
		expect(nextStep(work, 'exporter', 'ENG-102')).toBeNull();
		expect(nextStep(work, 'exporter')?.id).toBe('r');
	});

	it('a repo does not take a step that names one of its tickets', () => {
		expect(nextStep(KEPT, 'exporter')).toBeNull();
	});

	it('skips a step that is not ready', () => {
		expect(KEPT.steps.find((s) => s.id === 's3')?.ready).toBe(false);
		expect(nextStep(KEPT, 'exporter', 'ENG-103')).toBeNull();
	});

	it('skips a step that is settled', () => {
		const work: Work = {
			...KEPT,
			steps: [
				step({
					id: 'a',
					repo: 'infra',
					ticket: '',
					kind: 'action',
					ready: true,
					state: 'done'
				}),
				step({
					id: 'b',
					repo: 'infra',
					ticket: '',
					kind: 'action',
					ready: true,
					state: 'proven'
				}),
				step({
					id: 'c',
					repo: 'infra',
					ticket: '',
					kind: 'action',
					ready: true,
					state: 'proposed'
				})
			]
		};
		expect(nextStep(work, 'infra')?.id).toBe('c');
	});

	it('skips a check', () => {
		const work: Work = {
			...KEPT,
			steps: [
				step({
					id: 'k',
					repo: 'infra',
					ticket: '',
					kind: 'check',
					ready: true,
					state: 'proposed'
				}),
				step({
					id: 'n',
					repo: 'infra',
					ticket: '',
					kind: 'action',
					ready: true,
					state: 'proposed'
				})
			]
		};
		expect(nextStep(work, 'infra')?.id).toBe('n');
		expect(KEPT.steps.some((s) => s.kind === 'check' && s.ready)).toBe(true);
		expect(nextStep(KEPT, '')).toBeNull();
	});

	it('is null when no step is next', () => {
		expect(nextStep(ONE_REPO, 'scheduler')).toBeNull();
	});
});

describe('boxPlan', () => {
	it("orders a repo's tickets by column, none and unread first, then by stage, ties in record order", () => {
		const tickets = [
			{ ...ticketOf(KEPT, 'ENG-103'), key: 'T-dev', repo: 'exporter' },
			{ ...ticketOf(KEPT, 'ENG-101'), key: 'T-main-1', repo: 'exporter' },
			{ ...ticketOf(KEPT, 'ENG-104'), key: 'T-branch', repo: 'exporter' },
			{ ...ticketOf(KEPT, 'ENG-101'), key: 'T-main-2', repo: 'exporter' },
			{ ...ticketOf(KEPT, 'ENG-102'), key: 'T-pr', repo: 'exporter' },
			{ ...ticketOf(KEPT, 'ENG-104'), key: 'T-unread', repo: 'exporter', unread: true },
			{ ...ticketOf(KEPT, 'ENG-104'), key: 'T-none', repo: 'exporter', reached: '' }
		];
		const plan = boxPlan({ ...KEPT, tickets }, 'exporter');
		expect(plan.shown.map((t) => t.key)).toEqual(['T-none', 'T-unread', 'T-branch']);
		const all = boxPlan({ ...KEPT, tickets: tickets.slice(0, 5) }, 'exporter');
		expect(all.shown.map((t) => t.key)).toEqual(['T-branch', 'T-pr', 'T-dev']);
	});

	it('shows three tickets at most and counts the rest', () => {
		const work = manyTickets(KEPT, 'exporter', 5);
		expect(work.tickets.filter((t) => t.repo === 'exporter')).toHaveLength(5);
		const plan = boxPlan(work, 'exporter');
		expect(plan.shown).toHaveLength(3);
		expect(plan.more).toBe(2);
		expect(boxPlan(KEPT, 'exporter')).toMatchObject({ more: 0 });
		expect(boxPlan(KEPT, 'exporter').shown).toHaveLength(3);
	});

	it('keeps record order among tickets in the same column', () => {
		const work = manyTickets(KEPT, 'collector', 4);
		const keys = boxPlan(work, 'collector').shown.map((t) => t.key);
		expect(keys).toEqual(['ENG-101', 'ENG-200', 'ENG-201']);
	});

	it("only a repo's own tickets are shown; a Work that was not read keeps record order", () => {
		expect(boxPlan(KEPT, 'collector').shown.map((t) => t.key)).toEqual(['ENG-101']);
		expect(boxPlan(NOT_READ, 'exporter').shown.map((t) => t.key)).toEqual([
			'ENG-102',
			'ENG-103',
			'ENG-104'
		]);
	});

	it('a repo last-done is left out when a shown ticket carries the same commit', () => {
		const plan = boxPlan(KEPT, 'exporter');
		const repoLast = KEPT.repo_last.find((c) => c.repo === 'exporter');
		expect(repoLast?.id).toBe(lastCommit(ticketOf(KEPT, 'ENG-104'))?.id);
		expect(plan.repoLast).toBeNull();
	});

	it('a repo last-done is kept when the ticket that carries it is not shown', () => {
		const work = manyTickets(KEPT, 'exporter', 5);
		const hidden: Work = {
			...work,
			tickets: work.tickets.map((t) => (t.key === 'ENG-104' ? { ...t, reached: 'main' } : t))
		};
		const plan = boxPlan(hidden, 'exporter');
		expect(plan.shown.map((t) => t.key)).not.toContain('ENG-104');
		expect(plan.repoLast?.sha).toBe('8'.repeat(40));
	});

	it('a repo with no tickets has a repo last-done; so does a commit with no ticket', () => {
		const infra = boxPlan(KEPT, 'infra');
		expect(infra.shown).toEqual([]);
		expect(infra.more).toBe(0);
		expect(infra.repoLast).toMatchObject({
			repo: 'infra',
			ticket: '',
			subject: 'Add the export queue and bucket'
		});
		const collector = boxPlan(KEPT, 'collector');
		expect(collector.repoLast).toMatchObject({
			repo: 'collector',
			ticket: '',
			subject: 'Tidy the rollup config'
		});
	});

	it('has no repo last-done when the record names none', () => {
		expect(boxPlan(NOT_READ, 'infra').repoLast).toBeNull();
	});

	it('with every ticket drawn: none left as more, and a repo last-done only for a commit no ticket shows', () => {
		const five = manyTickets(KEPT, 'exporter', 5);
		const hidden: Work = {
			...five,
			tickets: five.tickets.map((t) => (t.key === 'ENG-104' ? { ...t, reached: 'main' } : t))
		};
		// with three drawn ENG-104 is left out, so the repo line says its commit
		expect(boxPlan(hidden, 'exporter').repoLast?.sha).toBe('8'.repeat(40));
		const all = boxPlan(hidden, 'exporter', Infinity);
		expect(all.shown.map((t) => t.key)).toHaveLength(5);
		expect(all.shown.map((t) => t.key)).toContain('ENG-104');
		expect(all.more).toBe(0);
		expect(all.repoLast).toBeNull();
		// ONE_REPO's newest commit is ENG-144's
		const one = boxPlan(ONE_REPO, 'scheduler', Infinity);
		expect(one.shown).toHaveLength(4);
		expect(one).toMatchObject({ more: 0, repoLast: null, repoNext: null });
		// a newest commit with no ticket
		const tidy: WorkCommit = {
			...ONE_REPO.repo_last[0],
			id: `scheduler:${'e'.repeat(40)}:`,
			sha: 'e'.repeat(40),
			ticket: '',
			subject: 'Tidy the scheduler config'
		};
		expect(boxPlan({ ...ONE_REPO, repo_last: [tidy] }, 'scheduler', Infinity).repoLast).toEqual(
			tidy
		);
		// without a cap given, three as before
		expect(boxPlan(five, 'exporter')).toEqual(boxPlan(five, 'exporter', 3));
	});

	it('takes the repo next from nextStep', () => {
		expect(boxPlan(KEPT, 'infra').repoNext?.id).toBe('s2');
		expect(boxPlan(KEPT, 'exporter').repoNext).toBeNull();
	});

	it("carries what each shown ticket shows, in the same order, and the repo's feed lines", () => {
		for (const [work, repo, cap] of [
			[KEPT, 'exporter', 3],
			[manyTickets(KEPT, 'exporter', 5), 'exporter', 3],
			[NOT_READ, 'exporter', 3],
			[ONE_REPO, 'scheduler', Infinity]
		] as const) {
			const plan = boxPlan(work, repo, cap);
			expect(plan.parts).toEqual(plan.shown.map((t) => ticketParts(work, t)));
			expect(plan.feeds).toEqual(feedLines(work, repo));
		}
		expect(boxPlan(KEPT, 'infra').parts).toEqual([]);
	});
});

describe('ticketParts', () => {
	it('a ticket read in full: its rail, whether a stop has a note, last done, next and "branch gone"', () => {
		const eng101 = ticketOf(KEPT, 'ENG-101');
		expect(ticketParts(KEPT, eng101)).toEqual({
			rail: true,
			note: false,
			last: lastCommit(eng101),
			next: null,
			gone: true
		});
		const eng102 = ticketOf(KEPT, 'ENG-102');
		expect(ticketParts(KEPT, eng102)).toEqual({
			rail: true,
			note: true,
			last: lastCommit(eng102),
			next: nextStep(KEPT, 'exporter', 'ENG-102'),
			gone: false
		});
		expect(ticketParts(KEPT, eng102).next?.id).toBe('s1');
		// "first seen" is a note too
		expect(ticketParts(KEPT, ticketOf(KEPT, 'ENG-104')).note).toBe(true);
	});

	it('a ticket with stages not read has no rail and so no note', () => {
		expect(ticketParts(OLDER, ticketOf(OLDER, 'ENG-123'))).toMatchObject({
			rail: false,
			note: false,
			last: null
		});
		const unread = ticketParts(NOT_READ, ticketOf(NOT_READ, 'ENG-102'));
		expect(unread).toMatchObject({ rail: false, note: false, last: null, gone: false });
		// what is still known still shows
		expect(unread.next?.id).toBe('s1');
		// a lost stop would carry a note, but there is no rail to hold it
		const lostStages = ticketOf(KEPT, 'ENG-102').stages;
		const ticket = { ...ticketOf(KEPT, 'ENG-102'), unread: true, stages: lostStages };
		expect(ticketParts(KEPT, ticket)).toMatchObject({ rail: false, note: false });
	});

	it('note is true exactly when a stop of the rail has a note', () => {
		for (const work of [KEPT, OLDER, ONE_REPO]) {
			for (const t of work.tickets.filter((t) => !t.unread)) {
				const stops = railStops(t.stages);
				expect(ticketParts(work, t).note).toBe(stops.some((s) => s.note !== ''));
				expect(railNoted(stops)).toBe(ticketParts(work, t).note);
			}
		}
		expect(railNoted(railStops([]))).toBe(false);
	});
});

describe('feedLines', () => {
	it("says what a repo feeds among the Work's repos, at most two lines", () => {
		expect(feedLines(KEPT, 'collector')).toEqual([
			{ text: '→ exporter: rollup topic', title: '→ exporter: rollup topic' }
		]);
		expect(feedLines(KEPT, 'exporter')).toEqual([]);
		const three: Work = {
			...KEPT,
			parts: KEPT.parts.map((p) =>
				p.repo === 'infra'
					? {
							...p,
							feeds: [
								{ repo: 'exporter', label: 'queue' },
								{ repo: 'exporter', label: 'bucket' },
								{ repo: 'collector', label: '' },
								{ repo: 'elsewhere', label: 'not in this Work' },
								{ repo: 'collector', label: 'rollup config' }
							]
						}
					: p
			)
		};
		expect(feedLines(three, 'infra')).toEqual([
			{ text: '→ exporter: queue · bucket', title: '→ exporter: queue · bucket' },
			{ text: '→ collector: rollup config', title: '→ collector: rollup config' }
		]);
	});
});

describe('repoWorkers', () => {
	it('lists the live agent first, then the other credited sessions, then a replaced agent', () => {
		const rows = repoWorkers(KEPT, 'exporter');
		expect(rows.map((r) => r.id)).toEqual([
			IDS.exporter,
			IDS.lead,
			IDS.spare,
			IDS.stranger,
			IDS.exporterFirst
		]);
		expect(rows.map((r) => r.agent)).toEqual([true, false, false, false, false]);
	});

	it('a live agent with commits is one worker row, not two', () => {
		const rows = repoWorkers(KEPT, 'exporter');
		expect(rows.filter((r) => r.id === IDS.exporter)).toHaveLength(1);
		expect(rows[0]).toMatchObject({
			who: 'eng-100-exporter',
			commits: 4,
			timing: 0,
			lastAt: '2026-12-06T11:00:00Z',
			replacedAt: '',
			agent: true
		});
		expect(rows[0].session?.id).toBe(IDS.exporter);
	});

	it('carries the credit counts and the time of the last commit', () => {
		const lead = repoWorkers(KEPT, 'exporter').find((r) => r.id === IDS.lead);
		expect(lead).toMatchObject({ who: 'export-lead', commits: 2, timing: 1, agent: false });
		expect(lead?.lastAt).toBe('2026-12-06T08:00:00Z');
	});

	it("keeps the name on the credit, and falls back to the session's own name when it has none", () => {
		const stranger = repoWorkers(KEPT, 'exporter').find((r) => r.id === IDS.stranger);
		expect(stranger).toMatchObject({ who: '', commits: 1, session: null });
		const unnamed: Work = {
			...KEPT,
			repo_credits: KEPT.repo_credits.map((c) =>
				c.session === IDS.spare ? { ...c, who: '' } : c
			)
		};
		expect(repoWorkers(unnamed, 'exporter').find((r) => r.id === IDS.spare)?.who).toBe(
			'sam-spare'
		);
	});

	it('lists a replaced agent that has no credit row, with the time it was replaced', () => {
		const old = repoWorkers(KEPT, 'exporter').at(-1);
		expect(old).toMatchObject({
			id: IDS.exporterFirst,
			who: 'eng-100-exporter-first',
			commits: 0,
			timing: 0,
			lastAt: '',
			replacedAt: '2026-12-04T08:00:00Z',
			agent: false
		});
		expect(old?.session?.how).toBe('agent');
	});

	it('does not list a replaced agent twice when it has a credit row', () => {
		const work: Work = {
			...KEPT,
			repo_credits: [
				...KEPT.repo_credits,
				{
					repo: 'exporter',
					session: IDS.exporterFirst,
					who: 'eng-100-exporter-first',
					commits: 2,
					timing: 0,
					last_at: noon(3)
				}
			]
		};
		const rows = repoWorkers(work, 'exporter').filter((r) => r.id === IDS.exporterFirst);
		expect(rows).toHaveLength(1);
		expect(rows[0]).toMatchObject({ commits: 2, replacedAt: '2026-12-04T08:00:00Z' });
	});

	it('lists one row per session id even when the credits repeat it', () => {
		const work: Work = {
			...KEPT,
			repo_credits: [...KEPT.repo_credits, KEPT.repo_credits[2]]
		};
		const ids = repoWorkers(work, 'exporter').map((r) => r.id);
		expect(new Set(ids).size).toBe(ids.length);
	});

	it('a repo with no agent names the sessions that committed there', () => {
		const rows = repoWorkers(KEPT, 'infra');
		expect(rows.map((r) => [r.id, r.who, r.agent, r.commits])).toEqual([
			[IDS.lead, 'export-lead', false, 1]
		]);
	});

	it('a repo with nobody is empty, and a Work that was not read has only live agents', () => {
		expect(repoWorkers(ONE_REPO, 'nowhere')).toEqual([]);
		expect(repoWorkers(NOT_READ, 'infra')).toEqual([]);
		expect(repoWorkers(NOT_READ, 'collector').map((r) => r.id)).toEqual([IDS.collector]);
	});
});
