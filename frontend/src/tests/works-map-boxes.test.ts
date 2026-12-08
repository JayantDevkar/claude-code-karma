import { afterEach, expect, it } from 'vitest';
import { cleanup, render } from '@testing-library/svelte';
import type { Work, WorkCommit, WorkTicket } from '$lib/api-types';
import TicketBlock from '$lib/components/works/TicketBlock.svelte';
import { IDS, KEPT, NOT_READ, OLDER } from './fixtures/works-chain';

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
