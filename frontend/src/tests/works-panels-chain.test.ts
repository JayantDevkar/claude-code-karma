import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render } from '@testing-library/svelte';
import type { Work, WorkCommit, WorkKeptBranch, WorkTicket } from '$lib/api-types';
import RepoPanel from '$lib/components/works/RepoPanel.svelte';
import TicketPanel from '$lib/components/works/TicketPanel.svelte';
import { IDS, KEPT, NOT_READ, OLDER } from './fixtures/works-chain';

afterEach(cleanup);

const NOW = Date.parse('2026-12-08T13:00:00Z');

const repoPanel = (work: Work, repo: string, joined = true) =>
	render(RepoPanel, { props: { work, repo, joined, now: NOW } });

const ticketPanel = (work: Work, repo: string, ticket: string, joined = true) =>
	render(TicketPanel, { props: { work, repo, ticket, joined, now: NOW } });

const flat = (el: Element | null | undefined) => el?.textContent?.replace(/\s+/g, ' ').trim() ?? '';

const ticketOf = (work: Work, key: string): WorkTicket => {
	const found = work.tickets.find((t) => t.key === key);
	if (!found) throw new Error(`no ticket ${key}`);
	return found;
};

const withTicket = (work: Work, key: string, over: Partial<WorkTicket>): Work => ({
	...work,
	tickets: work.tickets.map((t) => (t.key === key ? { ...t, ...over } : t))
});

const rails = (el: Element) => [...el.querySelectorAll('[role="img"]')];
const railName = (rail: Element) => rail.getAttribute('aria-label') ?? '';
const railStarts = (el: Element) => rails(el).map((r) => railName(r).split(':')[0]);
const commitRows = (el: Element) => [...el.querySelectorAll('li[data-commit]')];
const workerRows = (el: Element) => [...el.querySelectorAll('li[data-worker]')];

const whoSection = (container: HTMLElement) =>
	container.querySelector('[aria-labelledby="repo-agent-heading"]')!;

/** A commit of ENG-102 under a new id */
const commitOf = (over: Partial<WorkCommit>): WorkCommit => ({
	...ticketOf(KEPT, 'ENG-102').commits[3],
	...over
});

describe('RepoPanel, the chain', () => {
	it('repo panel: each ticket row has its rail, or "Stages not read"', () => {
		const { container } = repoPanel(KEPT, 'exporter');
		const rows = [...container.querySelectorAll('[data-ticket-row]')].map(
			(row) => row.closest('li')!
		);
		expect(rows).toHaveLength(3);
		expect(rows.map((li) => railStarts(li))).toEqual([['ENG-102'], ['ENG-103'], ['ENG-104']]);
		// the full size keeps a note line under every stop
		for (const li of rows) expect(li.querySelectorAll('[data-note]')).toHaveLength(4);
		// the row's link still names the ticket and sits clear of the rail
		expect(container.querySelector('a a')).toBeNull();
		expect(container.querySelectorAll('a[data-ticket]')).toHaveLength(3);
		// a kept branch is listed in the row, and its own rail is left for the ticket panel
		expect(rails(container)).toHaveLength(3);
		cleanup();

		const older = repoPanel(OLDER, 'exporter');
		const [read, unread] = [...older.container.querySelectorAll('[data-ticket-row]')].map(
			(row) => row.closest('li')!
		);
		expect(railStarts(read)).toEqual(['ENG-122']);
		expect(unread.textContent).toContain('ENG-123');
		expect(unread.textContent).toContain('Stages not read');
		expect(rails(unread)).toHaveLength(0);
		cleanup();

		const none = repoPanel(NOT_READ, 'exporter');
		expect(rails(none.container)).toHaveLength(0);
		expect(none.container.textContent?.match(/Stages not read/g)).toHaveLength(3);
	});

	it('repo panel: "Who worked here" lists the agent, then credited sessions with count and last time', () => {
		const { container } = repoPanel(KEPT, 'exporter');
		const section = whoSection(container);
		expect(flat(section.querySelector('h2'))).toBe('Who worked here');
		expect(section.querySelector('#repo-agent-heading')).not.toBeNull();
		expect(container.textContent).not.toContain('The agent');

		const agent = section.querySelector('[data-agent]')!;
		expect(agent.textContent).toContain('eng-100-exporter');
		const rows = workerRows(section);
		expect(rows.map((li) => li.getAttribute('data-worker'))).toEqual([
			IDS.lead,
			IDS.spare,
			IDS.stranger,
			IDS.exporterFirst
		]);
		// the agent comes first, and its own credit is not listed twice
		expect(
			agent.compareDocumentPosition(rows[0]) & Node.DOCUMENT_POSITION_FOLLOWING
		).toBeTruthy();
		expect(flat(rows[0])).toContain('export-lead');
		expect(flat(rows[0])).toContain('2 commits');
		expect(flat(rows[0])).toContain('last Dec 6');
		expect(flat(rows[1])).toContain('sam-spare');
		expect(flat(rows[1])).toContain('1 commit');
		expect(flat(rows[1])).not.toContain('1 commits');
		expect(flat(rows[1])).toContain('last Dec 5');
		// the lead's session is in karma: its name links
		expect(rows[0].querySelector('a')!.getAttribute('href')).toBe(`/s/${IDS.lead}`);
		expect(rows[1].querySelector('a')).toBeNull();
		// a session the Work's list does not hold is named by its short id and says so
		expect(flat(rows[2])).toContain('99999999');
		expect(flat(rows[2])).toContain("not in this Work's list");
	});

	it('repo panel: a count says how many are by timing; older output shows names and no counts', () => {
		const { container } = repoPanel(KEPT, 'exporter');
		const [lead, spare] = workerRows(container);
		expect(flat(lead)).toContain('2 commits · 1 by timing');
		expect(flat(spare)).not.toContain('by timing');
		cleanup();

		const older = repoPanel(OLDER, 'collector');
		const [row] = workerRows(older.container);
		expect(flat(row)).toContain('report-lead');
		expect(flat(row)).toContain('by timing');
		expect(flat(row)).not.toMatch(/\d/);
		expect(flat(row)).not.toContain('commit');
		expect(flat(row)).not.toContain('last');
		expect(older.container.textContent).not.toMatch(/\d+ commits?/);
	});

	it('repo panel: a replaced agent is listed with when it was replaced', () => {
		const { container } = repoPanel(KEPT, 'exporter');
		const replaced = workerRows(container).find(
			(li) => li.getAttribute('data-worker') === IDS.exporterFirst
		)!;
		expect(flat(replaced)).toContain('eng-100-exporter-first');
		expect(flat(replaced)).toContain('replaced Dec 4');
		// it made no commit the record credits, so no count is made up
		expect(flat(replaced)).not.toContain('commit');
	});

	it('repo panel: a repo with nobody reads "No agent"', () => {
		const work: Work = {
			...KEPT,
			repo_credits: KEPT.repo_credits.filter((c) => c.repo !== 'infra')
		};
		const joined = repoPanel(work, 'infra', true);
		const section = whoSection(joined.container);
		expect(flat(section.querySelector('p'))).toBe('No agent');
		expect(workerRows(section)).toHaveLength(0);
		expect(joined.container.textContent).not.toContain('the lead works here');
		cleanup();

		const unjoined = repoPanel(work, 'infra', false);
		expect(flat(whoSection(unjoined.container).querySelector('p'))).toBe('Agents not read');
		expect(unjoined.container.textContent).not.toContain('No agent');
		cleanup();

		// someone credited there is listed, with neither line
		const credited = repoPanel(KEPT, 'infra');
		expect(workerRows(credited.container).map((li) => flat(li))).toEqual([
			expect.stringContaining('export-lead')
		]);
		expect(credited.container.textContent).not.toContain('No agent');
	});

	it('repo panel: dropped tickets are listed at the foot with how far each got', () => {
		const { container } = repoPanel(KEPT, 'infra');
		const sections = [...container.querySelectorAll('section')];
		const last = sections[sections.length - 1];
		expect(last.getAttribute('aria-labelledby')).toBe('repo-dropped-heading');
		expect(flat(last.querySelector('h2'))).toBe('No longer in this Work');
		const [row] = [...last.querySelectorAll('li[data-dropped]')];
		expect(row.getAttribute('data-dropped')).toBe('ENG-105');
		expect(flat(row)).toContain('ENG-105');
		expect(flat(row)).toContain('Queue and bucket for export');
		expect(flat(row)).toContain('reached on dev');
		// a dropped ticket has no panel, so nothing links to one
		expect(last.querySelector('a')).toBeNull();
		expect(container.querySelector('a[data-ticket]')).toBeNull();
		cleanup();

		// a repo with nothing dropped has no such section
		const other = repoPanel(KEPT, 'exporter');
		expect(
			other.container.querySelector('[aria-labelledby="repo-dropped-heading"]')
		).toBeNull();
	});

	it('repo panel: a dropped ticket with no stage shows its key and title only', () => {
		const work: Work = {
			...KEPT,
			dropped: [{ key: 'ENG-106', repo: 'infra', title: 'Rotate the keys', reached: '' }]
		};
		const { container } = repoPanel(work, 'infra');
		const row = container.querySelector('li[data-dropped]')!;
		expect(flat(row)).toBe('ENG-106 Rotate the keys');
		expect(flat(row)).not.toContain('reached');
		cleanup();

		// a stage word the page does not know is shown as written
		const odd = repoPanel(
			{ ...work, dropped: [{ ...work.dropped[0], reached: 'staging' }] },
			'infra'
		);
		expect(flat(odd.container.querySelector('li[data-dropped]'))).toContain('reached staging');
	});
});

describe('TicketPanel, the chain', () => {
	it("ticket panel: the ticket's rail in full size with its notes in words", () => {
		const { container } = ticketPanel(KEPT, 'exporter', 'ENG-102');
		const [rail] = rails(container);
		expect(railName(rail)).toBe(
			'ENG-102: branch reached Dec 3; PR reached Dec 4; on dev reached Dec 6, no longer on dev; on main not reached'
		);
		const notes = [...rail.querySelectorAll('[data-note]')];
		expect(notes).toHaveLength(4);
		expect(notes.map((n) => flat(n))).toEqual(['', '', 'no longer on dev', '']);
		expect(notes[0].className).toContain('min-h-4');
		expect(notes[0].className).not.toContain('overflow-hidden');
		// a stop with no record says so in words
		const hollow = rails(ticketPanel(KEPT, 'exporter', 'ENG-103').container)[0];
		expect(flat(hollow.querySelector('[data-stop="pr"]'))).toContain('not recorded');
		cleanup();

		// the ticket's own stages, not the Work's, are read
		expect(ticketPanel(NOT_READ, 'exporter', 'ENG-102').container.textContent).toContain(
			'Stages not read'
		);
		cleanup();
		const unread = ticketPanel(OLDER, 'exporter', 'ENG-123');
		expect(rails(unread.container)).toHaveLength(0);
		expect(unread.container.textContent).toContain('Stages not read');
	});

	it('ticket panel: a rail per live branch when two have stages', () => {
		const { container } = ticketPanel(KEPT, 'exporter', 'ENG-102');
		expect(rails(container).map((r) => railName(r).split(':')[0])).toEqual([
			'ENG-102',
			'sam/eng-102-read',
			'sam/eng-102-write'
		]);
		expect(railName(rails(container)[2])).toContain('on dev reached Dec 6, no longer on dev');
		cleanup();

		// one branch with stages is the ticket's own rail again, so it gets none
		expect(railStarts(ticketPanel(KEPT, 'exporter', 'ENG-103').container)).toEqual(['ENG-103']);
		cleanup();

		// a history branch does not count: one live branch with stages is still one
		const history = ticketPanel(KEPT, 'exporter', 'ENG-104');
		expect(railStarts(history.container)).toEqual(['ENG-104']);
		cleanup();

		// a kept branch that counts, with a live one, makes two: each draws once
		const gone: WorkKeptBranch = {
			...ticketOf(KEPT, 'ENG-101').kept_branches[0],
			name: 'sam/eng-103-first',
			repo: 'exporter'
		};
		const mixed = ticketPanel(
			withTicket(KEPT, 'ENG-103', { kept_branches: [gone] }),
			'exporter',
			'ENG-103'
		);
		expect(railStarts(mixed.container)).toEqual([
			'ENG-103',
			'sam/eng-103-schedule',
			'sam/eng-103-first'
		]);
	});

	it("ticket panel: a kept branch's rail follows the same two-or-more rule, and a history branch never has one", () => {
		const keptRow = (el: HTMLElement, name: string) =>
			el.querySelector(`li[data-kept-branch="${name}"]`)!;

		// one live and one gone branch with stages make two: each has a rail named for the branch
		const gone: WorkKeptBranch = {
			...ticketOf(KEPT, 'ENG-101').kept_branches[0],
			name: 'sam/eng-103-first',
			repo: 'exporter'
		};
		const two = ticketPanel(
			withTicket(KEPT, 'ENG-103', { kept_branches: [gone] }),
			'exporter',
			'ENG-103'
		).container;
		expect(railStarts(keptRow(two, 'sam/eng-103-first'))).toEqual(['sam/eng-103-first']);
		expect(railStarts(two.querySelector('li[data-branch="sam/eng-103-schedule"]')!)).toEqual([
			'sam/eng-103-schedule'
		]);
		cleanup();

		// a branch only on origin counts the same way
		const origin: WorkKeptBranch = { ...gone, name: 'sam/eng-103-origin', mark: 'origin' };
		const both = ticketPanel(
			withTicket(KEPT, 'ENG-103', { kept_branches: [origin] }),
			'exporter',
			'ENG-103'
		).container;
		expect(railStarts(keptRow(both, 'sam/eng-103-origin'))).toEqual(['sam/eng-103-origin']);
		cleanup();

		// a history branch has none, with one counting branch...
		const old: WorkKeptBranch = { ...gone, name: 'sam/eng-102-old', mark: 'history' };
		const one = ticketPanel(KEPT, 'exporter', 'ENG-104').container;
		const oneRow = keptRow(one, 'sam/eng-104-retry-v1');
		expect(flat(oneRow)).toContain('history');
		expect(rails(oneRow)).toHaveLength(0);
		cleanup();

		// ...and with two, which still draw theirs
		const many = ticketPanel(
			withTicket(KEPT, 'ENG-102', { kept_branches: [old] }),
			'exporter',
			'ENG-102'
		).container;
		expect(flat(keptRow(many, 'sam/eng-102-old'))).toContain('history');
		expect(rails(keptRow(many, 'sam/eng-102-old'))).toHaveLength(0);
		expect(railStarts(many)).toEqual(['ENG-102', 'sam/eng-102-read', 'sam/eng-102-write']);
		cleanup();

		// a mark the page does not know draws no pill, counts for nothing and has no rail
		const odd = { ...gone, name: 'sam/eng-102-odd', mark: 'lost' } as unknown as WorkKeptBranch;
		const blank = { ...gone, name: 'sam/eng-102-blank', mark: '' } as unknown as WorkKeptBranch;
		const unknown = ticketPanel(
			withTicket(KEPT, 'ENG-103', { kept_branches: [odd, blank] }),
			'exporter',
			'ENG-103'
		).container;
		for (const name of ['sam/eng-102-odd', 'sam/eng-102-blank']) {
			expect(keptRow(unknown, name).querySelector('[data-kept-mark]')).toBeNull();
			expect(rails(keptRow(unknown, name))).toHaveLength(0);
		}
		expect(railStarts(unknown)).toEqual(['ENG-103']);
		cleanup();

		// the known marks each draw their pill
		const marks = ticketPanel(
			withTicket(KEPT, 'ENG-103', { kept_branches: [gone, origin, old] }),
			'exporter',
			'ENG-103'
		).container;
		expect(
			[...marks.querySelectorAll('[data-kept-mark]')].map((m) =>
				m.getAttribute('data-kept-mark')
			)
		).toEqual(['gone', 'origin', 'history']);
	});

	it('ticket panel: next shows a ready step for the ticket', () => {
		const { container } = ticketPanel(KEPT, 'exporter', 'ENG-102');
		const next = container.querySelector('[data-next]')!;
		expect(flat(next)).toBe('Next Keep the old reader behind a flag, or delete it?');
		cleanup();

		// a step that is not ready, a check, or one of another ticket is not "next"
		expect(
			ticketPanel(KEPT, 'exporter', 'ENG-103').container.querySelector('[data-next]')
		).toBeNull();
		cleanup();
		expect(
			ticketPanel(KEPT, 'collector', 'ENG-101').container.querySelector('[data-next]')
		).toBeNull();
	});

	it('ticket panel: a gone branch reads "branch gone" with its date, a history branch reads "history", an origin-only branch reads "on origin only"', () => {
		const gone = ticketPanel(KEPT, 'collector', 'ENG-101').container;
		const [goneRow] = [...gone.querySelectorAll('li[data-kept-branch]')];
		expect(goneRow.getAttribute('data-kept-branch')).toBe('sam/eng-101-rollups');
		expect(flat(goneRow)).toContain('branch gone');
		expect(flat(goneRow)).toContain('Dec 6');
		expect(flat(goneRow)).toContain('PR #41 merged');
		// the only counting branch: its stages are the ticket's own rail, so it has none
		expect(rails(goneRow)).toHaveLength(0);
		expect(railStarts(gone)).toEqual(['ENG-101']);
		cleanup();

		const history = ticketPanel(KEPT, 'exporter', 'ENG-104').container;
		const [historyRow] = [...history.querySelectorAll('li[data-kept-branch]')];
		expect(flat(historyRow)).toContain('sam/eng-104-retry-v1');
		expect(flat(historyRow)).toContain('history');
		expect(flat(historyRow)).not.toContain('branch gone');
		// no PR text, none shown
		expect(flat(historyRow)).not.toContain('PR #');
		// live branches come first, kept ones after
		const names = [...history.querySelectorAll('li[data-branch], li[data-kept-branch]')].map(
			(li) => li.getAttribute('data-branch') ?? li.getAttribute('data-kept-branch')
		);
		expect(names).toEqual(['sam/eng-104-retry', 'sam/eng-104-limits', 'sam/eng-104-retry-v1']);
		cleanup();

		const origin: WorkKeptBranch = {
			name: 'sam/eng-103-old',
			repo: 'exporter',
			pr: '',
			mark: 'origin',
			gone_at: '',
			stages: []
		};
		const nodate: WorkKeptBranch = { ...origin, name: 'sam/eng-103-lost', mark: 'gone' };
		const work = withTicket(KEPT, 'ENG-103', { kept_branches: [origin, nodate] });
		const both = ticketPanel(work, 'exporter', 'ENG-103').container;
		const [originRow, nodateRow] = [...both.querySelectorAll('li[data-kept-branch]')];
		expect(flat(originRow)).toContain('on origin only');
		// no stages, so no rail of its own
		expect(rails(originRow)).toHaveLength(0);
		expect(flat(nodateRow)).toContain('branch gone');
		expect(flat(nodateRow)).not.toMatch(/branch gone\s*·/);
		cleanup();

		// a ticket with only kept branches does not say it has no branch
		const onlyKept = ticketPanel(
			withTicket(KEPT, 'ENG-103', { branches: [], kept_branches: [origin] }),
			'exporter',
			'ENG-103'
		).container;
		expect(onlyKept.textContent).toContain('on origin only');
		expect(onlyKept.textContent).not.toContain('No branch yet');
	});

	it('ticket panel: commits latest first with who and how known, and "Showing 10 of 14"', () => {
		const { container } = ticketPanel(KEPT, 'exporter', 'ENG-103');
		const section = container.querySelector('[aria-labelledby="ticket-commits-heading"]')!;
		expect(flat(section.querySelector('h2'))).toBe('Commits, latest first');
		const rows = commitRows(section);
		expect(rows.map((li) => flat(li.querySelector('[data-subject]')))).toEqual([
			'Run the export every hour',
			'Add the schedule table',
			'Wire the timer',
			'Pair on the timer test'
		]);
		expect(flat(rows[0])).toContain('export-lead');
		expect(flat(rows[0])).toContain('Dec 6');
		expect(flat(rows[1])).toContain('export-lead · by timing');
		expect(flat(rows[2])).toContain('no session found');
		expect(flat(rows[3])).toContain('sam-spare · pairing');
		// the whole list is shown, so there is nothing to count
		expect(section.textContent).not.toContain('Showing');
		cleanup();

		const ten = Array.from({ length: 10 }, (_, i) =>
			commitOf({
				id: `exporter:${i}:ENG-102`,
				sha: String(i).repeat(40),
				subject: `Change ${i}`
			})
		);
		const cut = withTicket(KEPT, 'ENG-102', { commits: ten, commit_count: 14 });
		const more = ticketPanel(cut, 'exporter', 'ENG-102');
		expect(commitRows(more.container)).toHaveLength(10);
		expect(flat(more.container.querySelector('[data-showing]'))).toBe('Showing 10 of 14');
		cleanup();

		// older output holds only the newest of each repo: no count of the rest is drawn
		const older = withTicket(OLDER, 'ENG-122', {
			commits: ten,
			commit_count: 14
		});
		const noCount = ticketPanel(older, 'exporter', 'ENG-122');
		expect(commitRows(noCount.container)).toHaveLength(10);
		expect(noCount.container.textContent).not.toContain('Showing');
		cleanup();

		// a ticket with no commits has no list and no heading
		const none = ticketPanel(
			withTicket(KEPT, 'ENG-103', { commits: [] }),
			'exporter',
			'ENG-103'
		);
		expect(commitRows(none.container)).toHaveLength(0);
		expect(none.container.textContent).not.toContain('Commits, latest first');
	});

	it('ticket panel: two commits with the same sha and suffixed ids both draw', () => {
		const first = commitOf({ id: 'exporter:aaaaaaa:ENG-102', sha: 'a'.repeat(40) });
		const second = { ...first, id: 'exporter:aaaaaaa:ENG-102#2', subject: 'Same change again' };
		const { container } = ticketPanel(
			withTicket(KEPT, 'ENG-102', { commits: [first, second], commit_count: 2 }),
			'exporter',
			'ENG-102'
		);
		expect(commitRows(container).map((li) => li.getAttribute('data-commit'))).toEqual([
			'exporter:aaaaaaa:ENG-102',
			'exporter:aaaaaaa:ENG-102#2'
		]);
	});

	it('ticket panel: rewritten, gone and copied commits are marked; an unknown found word is shown as written', () => {
		const commits = [
			commitOf({ id: 'exporter:1:ENG-102', subject: 'here', found: 'here' }),
			commitOf({ id: 'exporter:2:ENG-102', subject: 'rewritten', found: 'rewritten' }),
			commitOf({ id: 'exporter:3:ENG-102', subject: 'gone', found: 'gone' }),
			commitOf({
				id: 'exporter:4:ENG-102',
				subject: 'other',
				found: 'other',
				raw_found: 'abandoned'
			}),
			commitOf({
				id: 'exporter:5:ENG-102',
				subject: 'copy',
				copied_from: 'f'.repeat(40),
				branches: ['dev', 'main']
			})
		];
		const { container } = ticketPanel(
			withTicket(KEPT, 'ENG-102', { commits, commit_count: 5 }),
			'exporter',
			'ENG-102'
		);
		const rows = commitRows(container);
		const [here, rewritten, gone, other, copy] = rows.map((li) => flat(li));
		expect(rows).toHaveLength(5);
		for (const word of ['rewritten', 'gone with its branch', 'abandoned', 'copied from']) {
			expect(here).not.toContain(word);
		}
		expect(rewritten).toContain('rewritten');
		expect(gone).toContain('gone with its branch');
		expect(other).toContain('abandoned');
		expect(copy).toContain('copied from fffffff');
		expect(copy).not.toContain('copied from ffffffff');
		// the branches a commit is on are named
		expect(copy).toContain('dev');
		expect(copy).toContain('main');
		cleanup();

		// the record's own rewritten commit draws the same way
		const real = ticketPanel(KEPT, 'exporter', 'ENG-102').container;
		expect(
			commitRows(real).filter((li) => flat(li).includes('rewritten')).length
		).toBeGreaterThan(0);
		cleanup();

		// a commit of another repo names its repo; one of the ticket's own does not
		const away = commitOf({
			id: 'infra:1:ENG-102',
			repo: 'infra',
			subject: 'Open the bucket'
		});
		const elsewhere = ticketPanel(
			withTicket(KEPT, 'ENG-102', { commits: [away, commits[0]], commit_count: 2 }),
			'exporter',
			'ENG-102'
		).container;
		const [awayRow, homeRow] = commitRows(elsewhere);
		expect(flat(awayRow)).toMatch(/·\s*infra/);
		expect(flat(homeRow)).not.toMatch(/·\s*exporter\b/);
	});
});
