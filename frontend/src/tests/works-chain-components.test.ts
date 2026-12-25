import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render } from '@testing-library/svelte';
import type { Work, WorkCommit, WorkTicket } from '$lib/api-types';
import CreditLine from '$lib/components/works/CreditLine.svelte';
import SessionMark from '$lib/components/works/SessionMark.svelte';
import SessionStrip from '$lib/components/works/SessionStrip.svelte';
import StageRail from '$lib/components/works/StageRail.svelte';
import { IDS, KEPT, NOT_READ, OLDER, ONE_REPO } from './fixtures/works-chain';

afterEach(cleanup);

const NOW = Date.parse('2026-12-04T13:00:00Z');

const ticketOf = (work: Work, key: string): WorkTicket => {
	const found = work.tickets.find((t) => t.key === key);
	if (!found) throw new Error(`no ticket ${key}`);
	return found;
};

const commitOf = (work: Work, sha: string): WorkCommit => {
	const found = work.tickets.flatMap((t) => t.commits).find((c) => c.sha.startsWith(sha));
	if (!found) throw new Error(`no commit ${sha}`);
	return found;
};

const stops = (container: HTMLElement) => [...container.querySelectorAll('[data-stop]')];

describe('StageRail', () => {
	it('four stops with states from the record, and a label that reads every stage', () => {
		const { container, getByRole } = render(StageRail, {
			props: { stages: ticketOf(KEPT, 'ENG-103').stages, label: 'ENG-103' }
		});
		expect(stops(container).map((s) => s.getAttribute('data-stop'))).toEqual([
			'branch',
			'pr',
			'dev',
			'main'
		]);
		expect(stops(container).map((s) => s.getAttribute('data-state'))).toEqual([
			'filled',
			'hollow',
			'filled',
			'empty'
		]);
		expect(getByRole('img').getAttribute('aria-label')).toBe(
			'ENG-103: branch reached Dec 5; PR not recorded; on dev reached Dec 6; on main not reached'
		);
		for (const text of ['branch', 'PR', 'on dev', 'on main']) {
			expect(container.textContent).toContain(text);
		}
		expect(container.textContent).toContain('Dec 5');
		expect(container.textContent).toContain('Dec 6');
	});

	it('dev with no PR draws PR hollow with "not recorded"', () => {
		const { container } = render(StageRail, {
			props: { stages: ticketOf(KEPT, 'ENG-103').stages }
		});
		const pr = container.querySelector('[data-stop="pr"]')!;
		expect(pr.getAttribute('data-state')).toBe('hollow');
		expect(pr.textContent).toContain('not recorded');
		expect(container.querySelector('[data-stop="main"]')!.textContent).not.toContain(
			'not recorded'
		);
	});

	it('a lost stop is dashed and says "no longer on dev"', () => {
		const { container, getByRole } = render(StageRail, {
			props: { stages: ticketOf(KEPT, 'ENG-102').stages }
		});
		const dev = container.querySelector('[data-stop="dev"]')!;
		expect(dev.getAttribute('data-state')).toBe('lost');
		expect(dev.textContent).toContain('no longer on dev');
		const dot = dev.querySelector('[data-dot]')!;
		expect(dot.className).toContain('border-dashed');
		expect(dot.className).toContain('border-[var(--warning)]');
		expect(getByRole('img').getAttribute('aria-label')).toContain('no longer on dev');
	});

	it('the line ends at the furthest filled stop', () => {
		const reach = (key: string) => {
			const { container } = render(StageRail, {
				props: { stages: ticketOf(KEPT, key).stages }
			});
			const line = container.querySelector<HTMLElement>('[data-line]');
			const furthest = stops(container).filter((s) => s.hasAttribute('data-furthest'));
			expect(furthest).toHaveLength(1);
			if (line)
				expect(furthest[0].getAttribute('data-stop')).toBe(line.getAttribute('data-to'));
			const result = [line?.getAttribute('data-to') ?? null, line?.style.width ?? null];
			cleanup();
			return result;
		};
		expect(reach('ENG-101')).toEqual(['main', '75%']);
		expect(reach('ENG-103')).toEqual(['dev', '50%']);
		// the lost dev stop does not carry the line past PR
		expect(reach('ENG-102')).toEqual(['pr', '25%']);
		// one stop filled: nothing to draw a line to
		expect(reach('ENG-104')).toEqual([null, null]);
	});

	it('null stages reads "Stages not read" and draws no stop', () => {
		const { container, getByText, queryByRole } = render(StageRail, {
			props: { stages: null }
		});
		expect(getByText('Stages not read')).toBeTruthy();
		expect(stops(container)).toHaveLength(0);
		expect(container.querySelector('[data-line]')).toBeNull();
		expect(queryByRole('img')).toBeNull();
	});

	it('box size draws a two-line note area only when a stop has a note', () => {
		const areas = (stages: WorkTicket['stages']) => {
			const { container } = render(StageRail, { props: { stages, size: 'box' } });
			const found = [...container.querySelectorAll('[data-note]')].map((n) =>
				n.className.split(' ').filter((c) => /^(min-|max-)?h-/.test(c))
			);
			cleanup();
			return found;
		};
		// ENG-101 reached every stage with no note: no note area at all
		expect(areas(ticketOf(KEPT, 'ENG-101').stages)).toEqual([]);
		// ENG-102 has "no longer on dev", ENG-103 "not recorded", ENG-104 "first seen"
		for (const key of ['ENG-102', 'ENG-103', 'ENG-104']) {
			const found = areas(ticketOf(KEPT, key).stages);
			expect(found, key).toHaveLength(4);
			// two 12px lines of the 10px note text, under every stop so the columns line up
			expect(
				found.every((heights) => heights.join() === 'h-6'),
				key
			).toBe(true);
		}
		// OLDER's "latest commit" and "not recorded"
		expect(areas(ticketOf(OLDER, 'ENG-121').stages)).toHaveLength(4);
		// the full size keeps its note line under every stop, noted or not
		const full = render(StageRail, { props: { stages: ticketOf(KEPT, 'ENG-101').stages } });
		expect(full.container.querySelectorAll('[data-note]')).toHaveLength(4);
	});

	it('box size keeps each label on one line and clips its note, with the full note in a title', () => {
		const { container } = render(StageRail, {
			props: { stages: ticketOf(KEPT, 'ENG-102').stages, size: 'box' }
		});
		for (const stop of stops(container)) {
			const label = stop.querySelector('[data-dot] + div')!;
			expect(label.className).toContain('whitespace-nowrap');
			// the date line is one line, and anything wider than the stop is hidden
			const date = stop.querySelector('[data-dot] + div + div')!;
			expect(date.className).toContain('whitespace-nowrap');
			expect(date.className).toContain('overflow-hidden');
			const note = stop.querySelector('[data-note]')!;
			expect(note.className).toContain('overflow-hidden');
			expect(note.className).toContain('h-6');
			expect(note.className).toContain('leading-3');
			// a note wraps between words only, never inside one
			expect(note.className).not.toContain('overflow-wrap');
			expect(note.className).not.toContain('break-');
		}
		const lost = container.querySelector('[data-stop="dev"] [data-note]')!;
		expect(lost.textContent?.trim()).toBe('no longer on dev');
		expect(lost.getAttribute('title')).toBe('no longer on dev');
		// an empty note has no title
		expect(
			container.querySelector('[data-stop="main"] [data-note]')!.hasAttribute('title')
		).toBe(false);
		cleanup();
		// the full size is unchanged
		const full = render(StageRail, { props: { stages: ticketOf(KEPT, 'ENG-102').stages } });
		const note = full.container.querySelector('[data-stop="dev"] [data-note]')!;
		expect(note.hasAttribute('title')).toBe(false);
		expect(note.className).not.toContain('overflow-hidden');
		expect(note.className).toContain('min-h-4');
		expect(note.className).toContain('[overflow-wrap:anywhere]');
		expect(
			full.container.querySelector('[data-stop="dev"] [data-dot] + div')!.className
		).not.toContain('whitespace-nowrap');
		for (const stop of stops(full.container)) {
			const date = stop.querySelector('[data-dot] + div + div')!;
			expect(date.className).not.toContain('whitespace-nowrap');
			expect(date.className).not.toContain('overflow-hidden');
		}
	});
});

describe('CreditLine', () => {
	const props = (commit: WorkCommit, over: { showRepo?: boolean; plain?: boolean } = {}) => ({
		work: KEPT,
		commit,
		now: NOW,
		...over
	});

	it('"by timing" and "no session found" are in the text', () => {
		const timing = render(CreditLine, { props: props(commitOf(KEPT, '2222')) });
		expect(timing.container.textContent).toContain('export-lead · by timing');
		expect(timing.container.querySelector('[data-mark]')!.getAttribute('data-mark')).toBe(
			'ring'
		);
		cleanup();
		const none = render(CreditLine, { props: props(commitOf(KEPT, '3333')) });
		expect(none.container.textContent).toContain('no session found');
		expect(none.container.querySelector('[data-mark]')!.getAttribute('data-mark')).toBe(
			'dashed'
		);
	});

	it('an unknown way is shown as written', () => {
		const { container } = render(CreditLine, { props: props(commitOf(KEPT, '4444')) });
		expect(container.textContent).toContain('sam-spare · pairing');
		expect(container.querySelector('[data-mark]')!.getAttribute('data-mark')).toBe('ring');
	});

	it('no link for a session karma has not indexed, and none at all when plain', () => {
		const collector = commitOf(KEPT, 'dddd');
		const linked = render(CreditLine, { props: props(collector) });
		expect(linked.container.querySelectorAll('a')).toHaveLength(1);
		expect(linked.container.querySelector('a')!.getAttribute('href')).toBe(
			`/s/${IDS.collector}`
		);
		cleanup();
		// the exporter session is in the list but has no ref
		const unindexed = render(CreditLine, { props: props(commitOf(KEPT, 'ffff')) });
		expect(unindexed.container.textContent).toContain('eng-100-exporter');
		expect(unindexed.container.querySelectorAll('a')).toHaveLength(0);
		cleanup();
		const plain = render(CreditLine, { props: props(collector, { plain: true }) });
		expect(plain.container.textContent).toContain('eng-100-collector');
		expect(plain.container.querySelectorAll('a')).toHaveLength(0);
	});

	it('links the name alone; the qualifier sits outside the anchor and the text reads the same', () => {
		const spareRef = {
			uuid: IDS.spare,
			project_encoded_name: '-Users-sam-export',
			title: null
		};
		const work = {
			...KEPT,
			sessions: KEPT.sessions.map((s) => (s.id === IDS.spare ? { ...s, ref: spareRef } : s))
		};
		const timing = render(CreditLine, {
			props: { work, commit: commitOf(KEPT, '2222'), now: NOW }
		});
		const anchor = timing.container.querySelector('a')!;
		expect(anchor.textContent).toBe('export-lead');
		expect(anchor.getAttribute('href')).toBe(`/s/${IDS.lead}`);
		expect(timing.container.textContent).toMatch(/export-lead · by timing/);
		cleanup();
		const other = render(CreditLine, {
			props: { work, commit: commitOf(KEPT, '4444'), now: NOW }
		});
		expect(other.container.querySelector('a')!.textContent).toBe('sam-spare');
		expect(other.container.textContent).toMatch(/sam-spare · pairing/);
		cleanup();
		// "no session found" names no one, so it is no link even when a session id is on the commit
		const none = render(CreditLine, {
			props: {
				work,
				commit: { ...commitOf(KEPT, '3333'), session: IDS.collector },
				now: NOW
			}
		});
		expect(none.container.querySelectorAll('a')).toHaveLength(0);
		expect(none.container.textContent).toContain('no session found');
	});

	it('shows the repo only when asked, and the age when the time reads', () => {
		const commit = commitOf(KEPT, 'dddd');
		const bare = render(CreditLine, { props: props(commit) });
		expect(bare.container.textContent).toMatch(/eng-100-collector\s*·\s*3 h ago/);
		cleanup();
		const withRepo = render(CreditLine, { props: props(commit, { showRepo: true }) });
		expect(withRepo.container.textContent).toMatch(
			/eng-100-collector\s*·\s*collector\s*·\s*3 h ago/
		);
		cleanup();
		const noTime = render(CreditLine, { props: props({ ...commit, at: '' }) });
		expect(noTime.container.textContent).not.toContain('ago');
	});
});

describe('SessionStrip', () => {
	const entries = (container: HTMLElement) => [...container.querySelectorAll('li[data-session]')];
	const details = (container: HTMLElement) =>
		entries(container).map((li) => li.querySelector('[data-detail]')!.textContent);

	it('record order, letters A B C, "leads now" on one entry', () => {
		const { container } = render(SessionStrip, { props: { work: KEPT } });
		const lis = entries(container);
		expect(lis.map((li) => li.getAttribute('data-session'))).toEqual(
			KEPT.sessions.map((s) => s.id)
		);
		expect(lis.map((li) => li.querySelector('[data-mark]')!.textContent)).toEqual([
			'A',
			'B',
			'C',
			'D',
			'E'
		]);
		const leading = lis.filter((li) => li.textContent!.includes('leads now'));
		expect(leading.map((li) => li.getAttribute('data-session'))).toEqual([IDS.lead]);
		expect(lis[0].textContent).toContain('export-lead');
		expect(details(container)).toEqual([
			'lead · 3 commits · 1 by timing',
			'agent · 5 commits',
			'agent · 4 commits',
			'agent · 0 commits',
			'borrowed · 1 commit'
		]);
		expect(container.textContent).toContain('1 commit with no session found');
		expect(
			container.querySelector('[data-unknown] [data-mark]')!.getAttribute('data-mark')
		).toBe('dashed');
	});

	it('an unknown join word is shown as written', () => {
		const { container } = render(SessionStrip, { props: { work: KEPT } });
		const spare = container.querySelector(`li[data-session="${IDS.spare}"] [data-detail]`)!;
		expect(spare.textContent).toMatch(/^borrowed · /);
		cleanup();
		const tookLead = render(SessionStrip, { props: { work: ONE_REPO } });
		expect(details(tookLead.container)).toEqual([
			'lead · 6 commits · 1 by timing',
			'took the lead · 2 commits'
		]);
		cleanup();
		const made = render(SessionStrip, {
			props: {
				work: {
					...ONE_REPO,
					sessions: ONE_REPO.sessions.map((s) => ({ ...s, how: 'commit' as const }))
				}
			}
		});
		expect(details(made.container)[0]).toMatch(/^made a commit · /);
	});

	it("links an entry's name to the session when karma has it, and only the name", () => {
		const { container } = render(SessionStrip, { props: { work: KEPT } });
		const lead = container.querySelector(`li[data-session="${IDS.lead}"]`)!;
		const links = lead.querySelectorAll('a');
		expect(links).toHaveLength(1);
		expect(links[0].getAttribute('href')).toBe(`/s/${IDS.lead}`);
		expect(links[0].textContent).toBe('export-lead');
		expect(lead.querySelector('[data-detail]')!.closest('a')).toBeNull();
		expect(lead.querySelector('[data-mark]')!.closest('a')).toBeNull();
		// the exporter session is in the list but karma has not indexed it
		const exporter = container.querySelector(`li[data-session="${IDS.exporter}"]`)!;
		expect(exporter.querySelector('a')).toBeNull();
		expect(exporter.textContent).toContain('eng-100-exporter');
		expect(container.querySelectorAll('a')).toHaveLength(
			KEPT.sessions.filter((s) => s.ref).length
		);
		expect(container.querySelector('a a')).toBeNull();
		cleanup();
		const odd = { ...KEPT.sessions[0], id: 'odd id/1', name: '' };
		const named = render(SessionStrip, { props: { work: { ...KEPT, sessions: [odd] } } });
		const link = named.container.querySelector('a')!;
		expect(link.getAttribute('href')).toBe('/s/odd%20id%2F1');
		expect(link.textContent).toBe('odd id/1');
	});

	it('nothing for a Work with no sessions; no "leads now" for a closed Work', () => {
		for (const work of [OLDER, NOT_READ]) {
			const { container } = render(SessionStrip, { props: { work } });
			expect(container.textContent?.trim()).toBe('');
			expect(container.querySelector('ul')).toBeNull();
			cleanup();
		}
		const closed = render(SessionStrip, { props: { work: { ...KEPT, closed: '2026-12-08' } } });
		expect(entries(closed.container)).toHaveLength(KEPT.sessions.length);
		expect(closed.container.textContent).not.toContain('leads now');
	});
});

describe('SessionMark', () => {
	it("a mark's classes do not depend on the session", () => {
		const classes = (mark: 'solid' | 'ring' | 'dashed', letter: string) => {
			const { container } = render(SessionMark, { props: { mark, letter } });
			const el = container.querySelector('[data-mark]')!;
			expect(el.getAttribute('aria-hidden')).toBe('true');
			cleanup();
			return el.className;
		};
		for (const mark of ['solid', 'ring', 'dashed'] as const) {
			expect(classes(mark, 'A')).toBe(classes(mark, 'B'));
			expect(classes(mark, 'A')).toBe(classes(mark, 'AB'));
		}
		expect(
			new Set([classes('solid', 'A'), classes('ring', 'A'), classes('dashed', 'A')]).size
		).toBe(3);
		// across a whole strip, every solid mark is drawn the same
		const strip = render(SessionStrip, { props: { work: KEPT } });
		const solid = [...strip.container.querySelectorAll('li[data-session] [data-mark]')].map(
			(el) => el.className
		);
		expect(new Set(solid).size).toBe(1);
		cleanup();
		// and a credit to two different sessions
		const first = render(CreditLine, {
			props: { work: KEPT, commit: commitOf(KEPT, 'dddd'), now: NOW }
		});
		const a = first.container.querySelector('[data-mark]')!.className;
		cleanup();
		const second = render(CreditLine, {
			props: { work: KEPT, commit: commitOf(KEPT, 'ffff'), now: NOW }
		});
		expect(second.container.querySelector('[data-mark]')!.className).toBe(a);
	});
});
