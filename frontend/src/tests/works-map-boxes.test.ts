import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, within } from '@testing-library/svelte';
import type { RepoCredit, Work, WorkCommit, WorkTicket } from '$lib/api-types';
import TicketBlock from '$lib/components/works/TicketBlock.svelte';
import WorkMap from '$lib/components/works/WorkMap.svelte';
import { boxPlan, repoWorkers, ticketParts } from '$lib/utils/works-chain';
import {
	boxHeight,
	boxText,
	COMPACT,
	FULL,
	ticketHeight,
	WIDE
} from '$lib/utils/works-map-geometry';
import { hasActionSteps, repoState } from '$lib/utils/works-view';
import { IDS, KEPT, manyTickets, NOT_READ, OLDER, ONE_REPO } from './fixtures/works-chain';

afterEach(cleanup);

const NOW = Date.parse('2026-12-06T13:00:00Z');

const ticketOf = (work: Work, key: string): WorkTicket => {
	const found = work.tickets.find((t) => t.key === key);
	if (!found) throw new Error(`no ticket ${key}`);
	return found;
};

const withTicket = (work: Work, key: string, patch: Partial<WorkTicket>): Work => ({
	...work,
	tickets: work.tickets.map((t) => (t.key === key ? { ...t, ...patch } : t))
});

const block = (work: Work, key: string, over: { title?: boolean } = {}) =>
	render(TicketBlock, { props: { work, ticket: ticketOf(work, key), now: NOW, ...over } });

it('TicketBlock: key and title link to the ticket panel', () => {
	const { container } = block(KEPT, 'ENG-101');
	const link = container.querySelector<HTMLAnchorElement>('a[data-ticket-link="ENG-101"]')!;
	expect(link.getAttribute('href')).toBe('/works/ENG-100/collector/ENG-101');
	expect(link.getAttribute('data-opener')).toBe('ticket:ENG-101');
	expect(link.hasAttribute('data-sveltekit-noscroll')).toBe(true);
	expect(link.textContent).toContain('ENG-101');
	expect(link.textContent).toContain('Emit hourly rollups');
	// the credit line links the session, and that link sits beside the ticket link, not in it
	expect(link.querySelector('a')).toBeNull();
	const session = container.querySelector<HTMLAnchorElement>(`a[href="/s/${IDS.collector}"]`)!;
	expect(session).toBeTruthy();
	expect(session.closest('[data-ticket-link]')).toBeNull();
	cleanup();
	const bare = block(KEPT, 'ENG-101', { title: false });
	const keyOnly = bare.container.querySelector('[data-ticket-link]')!;
	expect(keyOnly.textContent?.trim()).toBe('ENG-101');
	expect(keyOnly.getAttribute('href')).toBe('/works/ENG-100/collector/ENG-101');
});

it('TicketBlock: the rail, last done with who and how known, and next', () => {
	const { container, getByRole } = block(KEPT, 'ENG-102');
	expect(getByRole('img').getAttribute('aria-label')).toBe(
		'ENG-102: branch reached Dec 3; PR reached Dec 4; on dev reached Dec 6, no longer on dev; on main not reached'
	);
	expect(container.querySelectorAll('[data-stop]')).toHaveLength(4);
	const text = container.textContent ?? '';
	expect(text).toContain('Last done');
	expect(text).toContain('Write the export in one pass');
	expect(text).toContain('eng-100-exporter');
	expect(text).toContain('2 h ago');
	expect(container.querySelector('[data-mark]')!.getAttribute('data-mark')).toBe('solid');
	expect(text).toContain('Next');
	expect(text).toContain('Keep the old reader behind a flag, or delete it?');
	cleanup();
	const [first, ...rest] = ticketOf(KEPT, 'ENG-102').commits;
	const timing = block(
		withTicket(KEPT, 'ENG-102', { commits: [{ ...first, way: 'timing' }, ...rest] }),
		'ENG-102'
	);
	expect(timing.container.textContent).toContain('eng-100-exporter · by timing');
	expect(timing.container.querySelector('[data-mark]')!.getAttribute('data-mark')).toBe('ring');
});

it('TicketBlock: last done names the repo when the commit is in another one', () => {
	const own = block(KEPT, 'ENG-102');
	expect(own.container.textContent).not.toContain('· exporter');
	cleanup();
	const [first, ...rest] = ticketOf(KEPT, 'ENG-102').commits;
	const moved = withTicket(KEPT, 'ENG-102', {
		commits: [{ ...first, repo: 'infra' }, ...rest]
	});
	const { container } = block(moved, 'ENG-102');
	expect(container.textContent).toContain('Write the export in one pass');
	expect(container.textContent).toContain('· infra');
});

it('TicketBlock: no last-done line for a ticket with no commit', () => {
	const { container, getByRole } = block(withTicket(KEPT, 'ENG-104', { commits: [] }), 'ENG-104');
	expect(container.textContent).not.toContain('Last done');
	expect(container.querySelector('[data-mark]')).toBeNull();
	// the rail is still drawn
	expect(getByRole('img').getAttribute('aria-label')).toContain(
		'ENG-104: branch first seen Dec 7'
	);
	cleanup();
	const unread = block(OLDER, 'ENG-123');
	expect(unread.container.textContent).not.toContain('Last done');
});

it('TicketBlock: no next line when no ready step, and never a check or a step that is not ready', () => {
	// ENG-103's only step is not ready yet
	const waiting = block(KEPT, 'ENG-103');
	expect(waiting.container.textContent).toContain('Last done');
	expect(waiting.container.textContent).not.toContain('Next');
	cleanup();
	// a ready check on the same repo and ticket is not a next step either
	const check = {
		...KEPT.steps.find((s) => s.kind === 'check')!,
		repo: 'exporter',
		ticket: 'ENG-103'
	};
	const checked: Work = { ...KEPT, steps: [...KEPT.steps, check] };
	expect(check.ready).toBe(true);
	const { container } = block(checked, 'ENG-103');
	expect(container.textContent).not.toContain('Next');
	expect(container.textContent).not.toContain(check.text);
	cleanup();
	// a ready step of another ticket in the repo does not count
	const other = block(KEPT, 'ENG-104');
	expect(other.container.textContent).not.toContain('Next');
});

it('TicketBlock: "Stages not read" for an unread ticket and for a Work that was not read', () => {
	const unread = block(OLDER, 'ENG-123');
	expect(unread.container.textContent).toContain('Stages not read');
	expect(unread.container.querySelector('[data-stop]')).toBeNull();
	expect(unread.container.querySelector('[role="img"]')).toBeNull();
	cleanup();
	const none = block(NOT_READ, 'ENG-102');
	expect(none.container.textContent).toContain('Stages not read');
	expect(none.container.querySelector('[data-stop]')).toBeNull();
	cleanup();
	const read = block(OLDER, 'ENG-122');
	expect(read.container.textContent).not.toContain('Stages not read');
	expect(read.container.querySelectorAll('[data-stop]')).toHaveLength(4);
});

it('TicketBlock: "branch gone" for a ticket whose counting branch was deleted', () => {
	const gone = block(KEPT, 'ENG-101');
	expect(gone.container.textContent).toContain('branch gone');
	cleanup();
	// a live branch still counts
	const live = block(KEPT, 'ENG-102');
	expect(live.container.textContent).not.toContain('branch gone');
	cleanup();
	const kept = ticketOf(KEPT, 'ENG-101').kept_branches;
	const alive = withTicket(KEPT, 'ENG-101', {
		branches: ticketOf(KEPT, 'ENG-102').branches
	});
	expect(kept[0].mark).toBe('gone');
	expect(block(alive, 'ENG-101').container.textContent).not.toContain('branch gone');
	cleanup();
	// only the history mark: nothing was deleted
	const history = withTicket(KEPT, 'ENG-104', { branches: [] });
	expect(ticketOf(history, 'ENG-104').kept_branches[0].mark).toBe('history');
	expect(block(history, 'ENG-104').container.textContent).not.toContain('branch gone');
});

it('TicketBlock: the credit area always takes two lines and its title reads in full', () => {
	const withLast = (patch: Partial<WorkCommit>) => {
		const [first, ...rest] = ticketOf(KEPT, 'ENG-102').commits;
		return withTicket(KEPT, 'ENG-102', { commits: [{ ...first, ...patch }, ...rest] });
	};
	const credit = (work: Work) =>
		block(work, 'ENG-102').container.querySelector<HTMLElement>('[data-credit]')!;
	const titles = [
		[KEPT, 'eng-100-exporter · 2 h ago'],
		[withLast({ way: 'timing' }), 'eng-100-exporter · by timing · 2 h ago'],
		[withLast({ repo: 'infra' }), 'eng-100-exporter · infra · 2 h ago'],
		[
			withLast({ way: 'timing', repo: 'infra' }),
			'eng-100-exporter · by timing · infra · 2 h ago'
		],
		[withLast({ way: 'none', session: '', who: '' }), 'no session found · 2 h ago']
	] as const;
	for (const [work, title] of titles) {
		const area = credit(work);
		expect(area.getAttribute('title')).toBe(title);
		// two lines of 18px whatever the text, and nothing taller than that
		expect(area.className).toContain('h-9');
		expect(area.className).toContain('overflow-hidden');
		expect(area.className).not.toContain('max-h');
		cleanup();
	}
	// an unreadable age leaves no "undefined" and no trailing separator
	for (const [patch, title] of [
		[{ at: '' }, 'eng-100-exporter'],
		[{ at: 'not a time', repo: 'infra' }, 'eng-100-exporter · infra']
	] as const) {
		const text = credit(withLast(patch)).getAttribute('title')!;
		expect(text).toBe(title);
		expect(text).not.toContain('undefined');
		expect(text).not.toMatch(/[·\s]$/);
		cleanup();
	}
});

it('TicketBlock: a last commit that was rewritten or is gone says so in the credit area and its title', () => {
	const withLast = (patch: Partial<WorkCommit>) => {
		const [first, ...rest] = ticketOf(KEPT, 'ENG-102').commits;
		return withTicket(KEPT, 'ENG-102', { commits: [{ ...first, ...patch }, ...rest] });
	};
	for (const [patch, word] of [
		[{ found: 'rewritten' }, 'rewritten'],
		[{ found: 'gone' }, 'gone with its branch'],
		[{ found: 'other', raw_found: 'stashed' }, 'stashed']
	] as const) {
		const area = block(withLast(patch), 'ENG-102').container.querySelector<HTMLElement>(
			'[data-credit]'
		)!;
		expect(area.getAttribute('title')).toBe(`eng-100-exporter · 2 h ago · ${word}`);
		expect(area.textContent).toContain(word);
		expect(area.className).toContain('h-9');
		expect(area.className).toContain('overflow-hidden');
		cleanup();
	}
	const here = block(KEPT, 'ENG-102').container.querySelector('[data-credit]')!;
	expect(here.getAttribute('title')).toBe('eng-100-exporter · 2 h ago');
	expect(here.textContent).not.toMatch(/rewritten|gone/);
});

it('TicketBlock: the cut ticket link carries its key and title in full', () => {
	for (const title of [true, false]) {
		const link = block(KEPT, 'ENG-101', { title }).container.querySelector(
			'[data-ticket-link]'
		)!;
		expect(link.getAttribute('title')).toBe('ENG-101 Emit hourly rollups');
		cleanup();
	}
});

describe('WorkMap boxes', () => {
	const map = (
		work: Work,
		over: { compact?: boolean; activeRepo?: string; joined?: boolean } = {}
	) => render(WorkMap, { props: { work, joined: true, now: NOW, ...over } });

	const boxOf = (container: HTMLElement, repo: string) =>
		container.querySelector<HTMLElement>(`[data-box="${repo}"]`)!;

	const keysIn = (el: HTMLElement) =>
		[...el.querySelectorAll('[data-ticket-link]')].map((a) =>
			a.getAttribute('data-ticket-link')
		);

	const credited = (repo: string, n: number, who: string): RepoCredit => ({
		repo,
		session: `${String(n).padStart(8, '0')}-0000-4000-8000-000000000000`,
		who,
		commits: 1,
		timing: 0,
		last_at: ''
	});

	it('a box holds a ticket block per ticket', () => {
		const { container } = map(KEPT);
		expect(keysIn(boxOf(container, 'collector'))).toEqual(['ENG-101']);
		expect(keysIn(boxOf(container, 'exporter'))).toEqual(['ENG-104', 'ENG-102', 'ENG-103']);
		expect(keysIn(boxOf(container, 'infra'))).toEqual([]);
		const wrappers = [...container.querySelectorAll<HTMLElement>('[data-box-ticket]')];
		expect(wrappers).toHaveLength(4);
		for (const wrapper of wrappers) {
			expect(wrapper.querySelectorAll('[data-ticket-link]')).toHaveLength(1);
			expect(wrapper.querySelectorAll('[data-stop]')).toHaveLength(4);
			expect(wrapper.getAttribute('data-box-ticket')).toBe(
				wrapper.querySelector('[data-ticket-link]')!.getAttribute('data-ticket-link')
			);
		}
		// the block's own last done and next
		const eng102 = container.querySelector<HTMLElement>('[data-box-ticket="ENG-102"]')!;
		expect(eng102.textContent).toContain('Write the export in one pass');
		expect(eng102.textContent).toContain('Keep the old reader behind a flag, or delete it?');
	});

	it('the repo name is the link to the repo panel and the box is not a link', () => {
		const { container } = map(KEPT);
		const named = [...container.querySelectorAll('[data-repo]')];
		expect(named.map((el) => el.tagName)).toEqual(['A', 'A', 'A']);
		for (const repo of ['collector', 'exporter', 'infra']) {
			const box = boxOf(container, repo);
			expect(box.tagName).toBe('DIV');
			expect(box.closest('a')).toBeNull();
			expect(box.querySelector('a a')).toBeNull();
			const name = box.querySelector<HTMLAnchorElement>('a[data-repo]')!;
			expect(name.getAttribute('data-repo')).toBe(repo);
			expect(name.getAttribute('href')).toBe(`/works/ENG-100/${repo}`);
			expect(name.getAttribute('data-opener')).toBe(`repo:${repo}`);
			expect(name.hasAttribute('data-sveltekit-noscroll')).toBe(true);
			expect(name.textContent?.trim()).toBe(repo);
			expect(name.hasAttribute('aria-current')).toBe(false);
		}
		cleanup();
		const open = map(KEPT, { activeRepo: 'infra' });
		expect(
			open.container.querySelector('a[data-repo="infra"]')!.getAttribute('aria-current')
		).toBe('true');
	});

	it('five tickets: three shown, least far first, then "and 2 more" to the repo panel', () => {
		const { container } = map(manyTickets(KEPT, 'exporter', 5));
		const box = boxOf(container, 'exporter');
		// ENG-104 is on a branch, ENG-102 and ENG-200 have a PR; ENG-201 (PR) and ENG-103 (on dev) are left out
		expect(keysIn(box)).toEqual(['ENG-104', 'ENG-102', 'ENG-200']);
		const more = box.querySelector<HTMLAnchorElement>('a[data-more]')!;
		expect(more.textContent).toContain('and 2 more');
		expect(more.getAttribute('href')).toBe('/works/ENG-100/exporter');
		expect(more.hasAttribute('data-sveltekit-noscroll')).toBe(true);
		expect(more.hasAttribute('data-repo')).toBe(false);
		const lastTicket = box.querySelectorAll('[data-box-ticket]')[2];
		expect(
			lastTicket.compareDocumentPosition(more) & Node.DOCUMENT_POSITION_FOLLOWING
		).toBeTruthy();
		cleanup();
		const three = map(KEPT);
		expect(boxOf(three.container, 'exporter').querySelector('[data-more]')).toBeNull();
	});

	it('a repo with no tickets shows its last commit', () => {
		const { container } = map(KEPT);
		const box = boxOf(container, 'infra');
		expect(box.querySelector('[data-box-ticket]')).toBeNull();
		const last = box.querySelector<HTMLElement>('[data-repo-last]')!;
		expect(last.textContent).toContain('Last done');
		expect(
			last.querySelector('[title="Add the export queue and bucket"]')!.className
		).toContain('truncate');
		// who and when, with no link: the lead has a session page, but this line is plain
		const area = last.querySelector<HTMLElement>('[data-credit]')!;
		expect(area.textContent).toContain('export-lead');
		expect(area.getAttribute('title')).toBe('export-lead · 3 d ago');
		expect(area.className).toContain('h-9');
		expect(area.className).toContain('overflow-hidden');
		expect(area.querySelector('[data-mark]')!.getAttribute('data-mark')).toBe('solid');
		expect(last.querySelector('a')).toBeNull();
		// a repo that never committed has no last-done line
		cleanup();
		const quiet = map({ ...KEPT, repo_last: KEPT.repo_last.filter((c) => c.repo !== 'infra') });
		expect(boxOf(quiet.container, 'infra').querySelector('[data-repo-last]')).toBeNull();
	});

	it('a repo-level last commit that was rewritten says so in the credit area and its title', () => {
		const rewritten = {
			...KEPT,
			repo_last: KEPT.repo_last.map((c) =>
				c.repo === 'infra' ? { ...c, found: 'rewritten' } : c
			)
		};
		const { container } = map(rewritten);
		const area = boxOf(container, 'infra').querySelector<HTMLElement>(
			'[data-repo-last] [data-credit]'
		)!;
		expect(area.getAttribute('title')).toBe('export-lead · 3 d ago · rewritten');
		expect(area.textContent).toContain('rewritten');
		expect(area.className).toContain('h-9');
		expect(area.querySelector('a')).toBeNull();
	});

	it('the repo last-done is not repeated when a shown ticket carries that commit', () => {
		const newest = KEPT.repo_last.find((c) => c.repo === 'exporter')!;
		expect(newest.id).toBe(KEPT.tickets.find((t) => t.key === 'ENG-104')!.commits[0].id);
		const { container } = map(KEPT);
		const box = boxOf(container, 'exporter');
		expect(box.querySelector('[data-repo-last]')).toBeNull();
		expect(box.textContent?.match(/Retry when the file is short/g)).toHaveLength(1);
		// collector's newest commit has no ticket, so its box says it as well as ENG-101's
		expect(
			boxOf(container, 'collector').querySelector('[data-repo-last]')!.textContent
		).toContain('Tidy the rollup config');
		cleanup();
		// without ENG-104 in the box the repo line says it
		const without = map({ ...KEPT, tickets: KEPT.tickets.filter((t) => t.key !== 'ENG-104') });
		const line = boxOf(without.container, 'exporter').querySelector('[data-repo-last]')!;
		expect(line.textContent).toContain('Retry when the file is short');
	});

	it("a repo-level ready step shows as the box's next", () => {
		const { container } = map(KEPT);
		const next = boxOf(container, 'infra').querySelector<HTMLElement>('[data-repo-next]')!;
		expect(next.textContent).toContain('Next');
		const text = next.querySelector('[title="Apply the queue and bucket to dev"]')!;
		expect(text.textContent).toBe('Apply the queue and bucket to dev');
		expect(text.className).toContain('truncate');
		// a ticket's step is that ticket's next, not the box's
		expect(boxOf(container, 'exporter').querySelector('[data-repo-next]')).toBeNull();
		cleanup();
		const waiting = map({
			...KEPT,
			steps: KEPT.steps.map((s) => (s.id === 's2' ? { ...s, ready: false } : s))
		});
		expect(boxOf(waiting.container, 'infra').querySelector('[data-repo-next]')).toBeNull();
	});

	it('a repo with an agent and a second credited session names both', () => {
		const work: Work = {
			...KEPT,
			repo_credits: [
				...KEPT.repo_credits,
				{ ...credited('collector', 1, ''), session: IDS.lead }
			]
		};
		expect(repoWorkers(work, 'collector').map((w) => [w.who, w.agent])).toEqual([
			['eng-100-collector', true],
			['export-lead', false]
		]);
		const { container } = map(work);
		const who = boxOf(container, 'collector').querySelector<HTMLElement>('[data-workers]')!;
		expect(who.textContent).toContain('eng-100-collector, export-lead');
		expect(who.querySelector('[data-workers-more]')).toBeNull();
		const chip = who.querySelector('[data-tone]')!;
		expect(chip.textContent).toBe(repoState(work, 'collector').label);
		expect(chip.textContent).toBe('Idle');
		// more sessions than fit, and the repo's state, which needs you
		const exporter = boxOf(container, 'exporter').querySelector<HTMLElement>('[data-workers]')!;
		expect(exporter.textContent).toContain('eng-100-exporter, export-lead');
		expect(exporter.querySelector('[data-workers-more]')!.textContent).toBe('+3');
		expect(exporter.querySelector('[data-tone]')!.textContent).toBe('Needs you');
	});

	it('a repo with no agent names the session that committed there and has no state chip', () => {
		expect(repoWorkers(KEPT, 'infra').map((w) => [w.who, w.agent])).toEqual([
			['export-lead', false]
		]);
		const { container } = map(KEPT);
		const box = boxOf(container, 'infra');
		expect(box.querySelector('[data-workers]')!.textContent?.trim()).toBe('export-lead');
		expect(box.querySelector('[data-tone]')).toBeNull();
		expect(box.textContent).not.toContain('No agent');
	});

	it('a repo with neither reads "No agent"', () => {
		const work: Work = {
			...KEPT,
			repo_credits: KEPT.repo_credits.filter((c) => c.repo !== 'infra')
		};
		expect(repoWorkers(work, 'infra')).toEqual([]);
		const { container } = map(work);
		const box = boxOf(container, 'infra');
		expect(box.querySelector('[data-workers]')!.textContent?.trim()).toBe('No agent');
		expect(box.querySelector('[data-tone]')).toBeNull();
	});

	it('a repo with no one recorded reads "Agents not read" when the agents were not read', () => {
		const work: Work = {
			...KEPT,
			repo_credits: KEPT.repo_credits.filter((c) => c.repo !== 'infra')
		};
		const unjoined = map(work, { joined: false });
		const who = boxOf(unjoined.container, 'infra').querySelector('[data-workers]')!;
		expect(who.textContent?.trim()).toBe('Agents not read');
		expect(who.textContent).not.toContain('No agent');
		// a repo with someone recorded still names them
		expect(
			boxOf(unjoined.container, 'exporter').querySelector('[data-workers-names]')!.textContent
		).toBe('eng-100-exporter, export-lead');
		cleanup();
		const joined = map(work, { joined: true });
		expect(
			boxOf(joined.container, 'infra').querySelector('[data-workers]')!.textContent?.trim()
		).toBe('No agent');
		cleanup();
		// the small boxes are unchanged
		const compact = map(work, { joined: false, compact: true });
		expect(compact.container.querySelector('a[data-repo="infra"]')!.textContent).toMatch(
			/infra: no agent/
		);
	});

	it('sixty credited sessions: two names and "+58"', () => {
		const sixty = Array.from({ length: 60 }, (_, i) =>
			credited('infra', i + 1, `infra-${i + 1}`)
		);
		const work: Work = {
			...KEPT,
			repo_credits: [...KEPT.repo_credits.filter((c) => c.repo !== 'infra'), ...sixty]
		};
		expect(repoWorkers(work, 'infra')).toHaveLength(60);
		const { container } = map(work);
		const who = boxOf(container, 'infra').querySelector<HTMLElement>('[data-workers]')!;
		const names = who.querySelector<HTMLElement>('[data-workers-names]')!;
		expect(names.textContent).toBe('infra-1, infra-2');
		expect(names.className).toContain('truncate');
		const more = who.querySelector('[data-workers-more]')!;
		expect(more.textContent).toBe('+58');
		expect(more.getAttribute('aria-hidden')).toBe('true');
		expect(within(who).getByText('58 more sessions').className).toContain('sr-only');
		expect(who.querySelector('[data-tone]')).toBeNull();
	});

	it("each box's height is boxHeight of its plan, and each ticket's is ticketHeight of its parts", () => {
		const five = manyTickets(KEPT, 'exporter', 5);
		for (const work of [KEPT, five, NOT_READ]) {
			const { container } = map(work);
			const items = [
				...container.querySelectorAll<HTMLElement>('ul[aria-label="Repos"] > li')
			];
			expect(items).toHaveLength(3);
			for (const li of items) {
				const box = li.querySelector<HTMLElement>('[data-box]')!;
				const repo = box.getAttribute('data-box')!;
				expect(li.style.height).toBe(`${boxHeight(boxPlan(work, repo))}px`);
				expect(box.classList).toContain('h-full');
				expect(box.classList).toContain('overflow-hidden');
				// the part and feed lines take a fixed area too
				const text = box.querySelector<HTMLElement>('[data-box-text]')!;
				expect(text.style.height).toBe(`${boxText(boxPlan(work, repo).feeds.length)}px`);
				expect(text.classList).toContain('overflow-hidden');
			}
			for (const wrapper of container.querySelectorAll<HTMLElement>('[data-box-ticket]')) {
				const ticket = ticketOf(work, wrapper.getAttribute('data-box-ticket')!);
				expect(wrapper.style.height).toBe(`${ticketHeight(ticketParts(work, ticket))}px`);
				expect(wrapper.classList).toContain('overflow-hidden');
			}
			cleanup();
		}
		// a box with nothing extra keeps the floor
		const bare = map({ ...KEPT, tickets: [], repo_last: [], steps: [] });
		for (const li of bare.container.querySelectorAll<HTMLElement>(
			'ul[aria-label="Repos"] > li'
		))
			expect(li.style.height).toBe(`${FULL.h}px`);
	});

	it('a ticket box is as tall as what the ticket shows', () => {
		const heights = (work: Work) => {
			const { container } = map(work);
			const found = new Map(
				[...container.querySelectorAll<HTMLElement>('[data-box-ticket]')].map((w) => [
					w.getAttribute('data-box-ticket'),
					w.style.height
				])
			);
			cleanup();
			return found;
		};
		const read = heights(KEPT);
		const notRead = heights(NOT_READ);
		// stages not read: one short line in place of the rail
		for (const key of ['ENG-101', 'ENG-102', 'ENG-103', 'ENG-104']) {
			expect(parseFloat(notRead.get(key)!), key).toBeLessThan(parseFloat(read.get(key)!));
		}
		// ENG-102 has a next step and ENG-103 has none; both have a note and a last done
		expect(parseFloat(read.get('ENG-102')!)).toBeGreaterThan(parseFloat(read.get('ENG-103')!));
		// a ticket with no commit has no last-done block
		const noCommit = heights(withTicket(KEPT, 'ENG-104', { commits: [] }));
		expect(parseFloat(noCommit.get('ENG-104')!)).toBeLessThan(parseFloat(read.get('ENG-104')!));
	});

	it('a ticket with no note has no note area in its box', () => {
		const { container } = map(KEPT);
		// ENG-101 reached every stage with no note
		const eng101 = container.querySelector('[data-box-ticket="ENG-101"]')!;
		expect(eng101.querySelectorAll('[data-stop]')).toHaveLength(4);
		expect(eng101.querySelector('[data-note]')).toBeNull();
		const eng102 = container.querySelector('[data-box-ticket="ENG-102"]')!;
		expect(eng102.querySelectorAll('[data-note]')).toHaveLength(4);
		expect(eng102.querySelector('[data-note][title="no longer on dev"]')).not.toBeNull();
	});

	it('the boxes are wide when any box draws a ticket, and as before when none does', () => {
		const widths = (work: Work, over: { compact?: boolean } = {}) => {
			const { container } = map(work, over);
			const found = [
				...container.querySelectorAll<HTMLElement>('ul[aria-label="Repos"] > li')
			].map((li) => li.style.width);
			cleanup();
			return found;
		};
		expect(widths(KEPT)).toEqual(Array(3).fill(`${WIDE.w}px`));
		expect(widths(NOT_READ)).toEqual(Array(3).fill(`${WIDE.w}px`));
		expect(widths({ ...KEPT, tickets: [] })).toEqual(Array(3).fill(`${FULL.w}px`));
		expect(widths(KEPT, { compact: true })).toEqual(Array(3).fill(`${COMPACT.w}px`));
		// the wrapping list (no feeds, so no map) takes the same width
		expect(widths(OLDER)).toEqual(Array(2).fill(`${WIDE.w}px`));
		const parts = [
			{ repo: 'collector', part: 'Collects', feeds: [] },
			{ repo: 'exporter', part: 'Reports', feeds: [] }
		];
		expect(widths({ ...OLDER, tickets: [], parts })).toEqual(Array(2).fill(`${FULL.w}px`));
		// the map is laid out for the wide box
		const { container } = map(KEPT);
		const drawn = container.querySelector<HTMLElement>('[data-map-box] > div')!;
		const lefts = [
			...container.querySelectorAll<HTMLElement>('ul[aria-label="Repos"] > li')
		].map((li) => parseFloat(li.style.left));
		const gap = Math.max(...lefts) - Math.min(...lefts);
		expect(gap).toBe(WIDE.w + WIDE.colGap);
		expect(parseFloat(drawn.style.width)).toBeGreaterThanOrEqual(Math.max(...lefts) + WIDE.w);
	});

	it('in the wrapping list a ticket is as tall as its content', () => {
		expect(OLDER.parts).toEqual([]);
		const { container } = map(OLDER);
		expect(container.querySelector('svg[data-map]')).toBeNull();
		const wrappers = [...container.querySelectorAll<HTMLElement>('[data-box-ticket]')];
		// exporter's box comes first: its agent is listed before the tickets
		expect(wrappers.map((w) => w.getAttribute('data-box-ticket'))).toEqual([
			'ENG-123',
			'ENG-122',
			'ENG-121'
		]);
		for (const wrapper of wrappers) {
			expect(wrapper.style.height).toBe('');
			expect(wrapper.classList).not.toContain('overflow-hidden');
		}
		for (const text of container.querySelectorAll<HTMLElement>('[data-box-text]')) {
			expect(text.style.height).toBe('');
			expect(text.classList).not.toContain('overflow-hidden');
		}
	});

	it("each of the box's repo lines sits under its own rule", () => {
		const five = manyTickets(KEPT, 'exporter', 5);
		const hidden: Work = {
			...five,
			tickets: five.tickets.map((t) => (t.key === 'ENG-104' ? { ...t, reached: 'main' } : t)),
			steps: [...five.steps, { ...KEPT.steps[1], id: 's9', repo: 'exporter' }]
		};
		const plan = boxPlan(hidden, 'exporter');
		expect(plan.more).toBeGreaterThan(0);
		expect(plan.repoLast).not.toBeNull();
		expect(plan.repoNext).not.toBeNull();
		const { container } = map(hidden);
		const box = boxOf(container, 'exporter');
		for (const line of [
			box.querySelector('[data-more]')!,
			box.querySelector('[data-repo-last]')!,
			box.querySelector('[data-repo-next]')!
		]) {
			const rule = line.closest('.border-t')!;
			expect(rule).not.toBeNull();
			expect(rule.closest('[data-box-ticket]')).toBeNull();
			// one line to a rule
			expect(
				rule.querySelectorAll('[data-more], [data-repo-last], [data-repo-next]')
			).toHaveLength(1);
		}
	});

	it('with a panel open the boxes are the small ones, unchanged', () => {
		const { container } = map(KEPT, { compact: true, activeRepo: 'infra' });
		expect(container.querySelector('[data-map-box]')!.getAttribute('data-compact')).toBe(
			'true'
		);
		for (const gone of [
			'[data-box]',
			'[data-box-ticket]',
			'[data-ticket-link]',
			'[data-workers]',
			'[data-repo-last]',
			'[data-repo-next]',
			'[data-more]',
			'[data-feed]'
		]) {
			expect(container.querySelector(gone)).toBeNull();
		}
		for (const li of container.querySelectorAll<HTMLElement>('ul[aria-label="Repos"] > li')) {
			expect(li.style.height).toBe(`${COMPACT.h}px`);
		}
		const links = [...container.querySelectorAll<HTMLAnchorElement>('a[data-repo]')];
		expect(links).toHaveLength(3);
		for (const a of links) {
			expect(a.querySelector('[data-repo-dot]')).not.toBeNull();
			expect(a.hasAttribute('data-sveltekit-noscroll')).toBe(true);
		}
		const infra = container.querySelector('a[data-repo="infra"]')!;
		expect(infra.textContent).toMatch(/infra: no agent/);
		expect(infra.getAttribute('aria-current')).toBe('true');
		expect(container.querySelector('a[data-repo="collector"]')!.textContent).toMatch(
			/collector: idle/
		);
	});

	it('one repo: a heading linking to the repo panel, and a box per ticket', () => {
		const { container, getByRole } = map(ONE_REPO);
		expect(container.querySelector('[data-box]')).toBeNull();
		const named = [...container.querySelectorAll<HTMLAnchorElement>('[data-repo]')];
		expect(named).toHaveLength(1);
		const link = named[0];
		expect(link.tagName).toBe('A');
		expect(getByRole('heading', { name: 'scheduler' }).contains(link)).toBe(true);
		expect(link.getAttribute('href')).toBe('/works/ENG-140/scheduler');
		expect(link.getAttribute('data-opener')).toBe('repo:scheduler');
		expect(link.hasAttribute('data-sveltekit-noscroll')).toBe(true);
		expect(link.textContent?.trim()).toBe('scheduler');
		expect(container.textContent).toContain('All four tickets');
		// who works here, as in a repo box: no live agent, so no state chip
		const who = container.querySelector<HTMLElement>('[data-workers]')!;
		expect(who.textContent?.trim()).toBe('sched-lead, sched-night');
		expect(who.querySelector('[data-tone]')).toBeNull();
		// every ticket, least far first, each in its own box with its key and title
		const boxes = [...container.querySelectorAll<HTMLElement>('[data-box-ticket]')];
		expect(boxes.map((b) => b.getAttribute('data-box-ticket'))).toEqual([
			'ENG-144',
			'ENG-143',
			'ENG-141',
			'ENG-142'
		]);
		for (const box of boxes) {
			const key = box.getAttribute('data-box-ticket')!;
			expect(keysIn(box)).toEqual([key]);
			expect(box.querySelector('[data-ticket-link]')!.textContent).toContain(
				ticketOf(ONE_REPO, key).title
			);
			expect(box.querySelectorAll('[data-stop]')).toHaveLength(4);
			// as tall as its content
			expect(box.style.height).toBe('');
			expect(box.classList).not.toContain('overflow-hidden');
			expect(
				link.compareDocumentPosition(box) & Node.DOCUMENT_POSITION_FOLLOWING
			).toBeTruthy();
		}
		expect(container.querySelector('[data-more]')).toBeNull();
		expect(container.querySelector('a a')).toBeNull();
		cleanup();
		// a live agent that needs you: the count, the agent named first, and its state
		const asked: Work = {
			...ONE_REPO,
			peers: [
				{
					...KEPT.peers[0],
					repo: 'scheduler',
					name: 'eng-140-scheduler',
					session_id: IDS.schedNight,
					needs: 'Pick one retry limit'
				}
			]
		};
		const live = map(asked);
		expect(within(live.container).getByText('1 thing needs you').className).toContain(
			'sr-only'
		);
		const liveWho = live.container.querySelector<HTMLElement>('[data-workers]')!;
		expect(liveWho.querySelector('[data-workers-names]')!.textContent).toBe(
			'eng-140-scheduler, sched-lead'
		);
		expect(liveWho.querySelector('[data-tone]')!.textContent).toBe(
			repoState(asked, 'scheduler').label
		);
		cleanup();
		// no one recorded: "No agent", or "Agents not read" when the agents were not read
		const nobody: Work = { ...ONE_REPO, repo_credits: [] };
		expect(map(nobody).container.querySelector('[data-workers]')!.textContent?.trim()).toBe(
			'No agent'
		);
		cleanup();
		expect(
			map(nobody, { joined: false })
				.container.querySelector('[data-workers]')!
				.textContent?.trim()
		).toBe('Agents not read');
	});

	it("one repo: the repo's own last done and next sit under the heading", () => {
		const tidy: WorkCommit = {
			...ONE_REPO.repo_last[0],
			id: `scheduler:${'e'.repeat(40)}:`,
			sha: 'e'.repeat(40),
			ticket: '',
			at: '2026-12-06T10:00:00Z',
			subject: 'Tidy the scheduler config'
		};
		const { container } = map({ ...ONE_REPO, repo_last: [tidy] });
		expect(container.querySelector('[data-box]')).toBeNull();
		const last = container.querySelector<HTMLElement>('[data-repo-last]')!;
		expect(last.textContent).toContain('Last done');
		expect(last.querySelector('[title="Tidy the scheduler config"]')!.className).toContain(
			'truncate'
		);
		const area = last.querySelector<HTMLElement>('[data-credit]')!;
		expect(area.textContent).toContain('sched-night');
		expect(area.getAttribute('title')).toBe('sched-night · 3 h ago');
		expect(area.querySelector('a')).toBeNull();
		expect(last.closest('[data-box-ticket]')).toBeNull();
		const first = container.querySelector('[data-box-ticket]')!;
		expect(last.compareDocumentPosition(first) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
		expect(container.querySelector('[data-repo-next]')).toBeNull();
		cleanup();
		// a ready step with no ticket
		const step = { ...KEPT.steps[1], repo: 'scheduler', text: 'Turn the old cron off on dev' };
		expect(step).toMatchObject({ ticket: '', ready: true, kind: 'action' });
		const next = map({ ...ONE_REPO, steps: [step] });
		const line = next.container.querySelector<HTMLElement>('[data-repo-next]')!;
		expect(line.textContent).toContain('Next');
		expect(line.querySelector('[title="Turn the old cron off on dev"]')!.textContent).toBe(
			'Turn the old cron off on dev'
		);
		expect(line.closest('[data-box-ticket]')).toBeNull();
		expect(
			line.compareDocumentPosition(next.container.querySelector('[data-box-ticket]')!) &
				Node.DOCUMENT_POSITION_FOLLOWING
		).toBeTruthy();
		expect(next.container.querySelector('[data-repo-last]')).toBeNull();
		cleanup();
		// ONE_REPO as it is: its newest commit is shown in ENG-144's box, and every step has a ticket
		const plain = map(ONE_REPO);
		expect(plain.container.querySelector('[data-repo-last]')).toBeNull();
		expect(plain.container.querySelector('[data-repo-next]')).toBeNull();
		expect(plain.container.querySelector('[data-box-ticket="ENG-144"]')!.textContent).toContain(
			'Add pause and resume'
		);
	});

	it('one repo: each ticket box is at least 260 px wide and as tall as its content', () => {
		const { container } = map(ONE_REPO);
		const grid = container.querySelector('ul[aria-label="Tickets in scheduler"]')!;
		expect(grid.className).toContain(
			'grid-cols-[repeat(auto-fill,minmax(min(100%,260px),1fr))]'
		);
		for (const box of container.querySelectorAll<HTMLElement>('[data-box-ticket]')) {
			expect(box.style.height).toBe('');
			expect(box.classList).not.toContain('overflow-hidden');
		}
		// no stop of ONE_REPO's tickets has a note, so no rail has a note area
		expect(container.querySelectorAll('[data-stop]')).toHaveLength(16);
		expect(container.querySelector('[data-note]')).toBeNull();
	});

	it('one repo with twenty tickets draws twenty boxes', () => {
		const twenty = manyTickets(ONE_REPO, 'scheduler', 20);
		expect(twenty.tickets).toHaveLength(20);
		const { container } = map(twenty);
		expect(container.querySelectorAll('[data-box-ticket]')).toHaveLength(20);
		expect(new Set(keysIn(container)).size).toBe(20);
		expect(container.querySelector('[data-more]')).toBeNull();
		expect(container.querySelector('[data-box]')).toBeNull();
		expect(container.querySelectorAll('[data-repo]')).toHaveLength(1);
	});

	it('one repo with no tickets draws the repo box', () => {
		const { container, queryByRole } = map({ ...ONE_REPO, tickets: [] });
		const box = boxOf(container, 'scheduler');
		expect(box).toBeTruthy();
		expect(box.querySelector('a[data-repo="scheduler"]')!.getAttribute('data-opener')).toBe(
			'repo:scheduler'
		);
		expect(container.querySelector('[data-box-ticket]')).toBeNull();
		expect(box.querySelector('[data-repo-last]')!.textContent).toContain(
			'Add pause and resume'
		);
		expect(queryByRole('heading')).toBeNull();
		cleanup();
		// with a panel open a one-repo Work keeps the small box
		const small = map(ONE_REPO, { compact: true, activeRepo: 'scheduler' });
		expect(small.container.querySelector('[data-box-ticket]')).toBeNull();
		expect(small.container.querySelector('[data-box]')).toBeNull();
		expect(small.queryByRole('heading')).toBeNull();
		const links = small.container.querySelectorAll('a[data-repo]');
		expect(links).toHaveLength(1);
		expect(links[0].querySelector('[data-repo-dot]')).not.toBeNull();
	});

	it('"Next steps are not recorded for this Work" is said once, and not when steps exist', () => {
		const LINE = 'Next steps are not recorded for this Work';
		const checksOnly: Work = { ...KEPT, steps: KEPT.steps.filter((s) => s.kind === 'check') };
		const noFeeds: Work = {
			...checksOnly,
			parts: checksOnly.parts.map((p) => ({ ...p, feeds: [] }))
		};
		expect(hasActionSteps(ONE_REPO)).toBe(false);
		expect(hasActionSteps(checksOnly)).toBe(false);
		const layouts: [string, Work, { compact?: boolean }, string][] = [
			['one repo', ONE_REPO, {}, '[data-box-ticket]'],
			['one repo, panel open', ONE_REPO, { compact: true }, 'a[data-repo]'],
			['map', checksOnly, {}, 'svg[data-map]'],
			['wrapping list', noFeeds, {}, '[data-box]'],
			['map, panel open', checksOnly, { compact: true }, 'svg[data-map]']
		];
		for (const [name, work, over, drawn] of layouts) {
			const { container } = map(work, over);
			expect(container.querySelector(drawn), name).not.toBeNull();
			expect(container.querySelectorAll('[data-no-steps]'), name).toHaveLength(1);
			expect(container.textContent?.split(LINE), name).toHaveLength(2);
			// under the map, not inside it
			const mapBox = container.querySelector('[data-map-box]')!;
			const line = container.querySelector('[data-no-steps]')!;
			expect(mapBox.contains(line), name).toBe(false);
			expect(
				mapBox.compareDocumentPosition(line) & Node.DOCUMENT_POSITION_FOLLOWING
			).toBeTruthy();
			cleanup();
		}
		const toDo: Work = { ...ONE_REPO, steps: [{ ...KEPT.steps[1], repo: 'scheduler' }] };
		expect(hasActionSteps(KEPT)).toBe(true);
		expect(hasActionSteps(toDo)).toBe(true);
		for (const work of [
			KEPT,
			toDo,
			{ ...ONE_REPO, closed: '2026-12-05' },
			{ ...checksOnly, closed: '2026-12-05' }
		]) {
			const { container } = map(work);
			expect(container.querySelector('[data-no-steps]')).toBeNull();
			expect(container.textContent).not.toContain(LINE);
			cleanup();
		}
	});
});
