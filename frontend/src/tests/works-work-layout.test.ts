import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, cleanup, waitFor } from '@testing-library/svelte';
import { tick } from 'svelte';
import type { Writable } from 'svelte/store';
import type { Work, WorksResponse } from '$lib/api-types';
import { installMemoryStorage, MemoryStorage } from './fixtures/memory-storage';
import { unrecorded, WORK } from './fixtures/works-command-center';
import {
	IDS,
	KEPT,
	NOT_READ,
	OLDER,
	ONE_REPO,
	UNNAMED_LEAD,
	manyTickets
} from './fixtures/works-chain';
import Harness from './fixtures/WorkLayoutHarness.svelte';

vi.mock('$app/navigation', () => ({ afterNavigate: vi.fn(), goto: vi.fn() }));
vi.mock('$app/stores', async () => {
	const { writable } = await import('svelte/store');
	return { page: writable({ url: new URL('http://localhost/works/ENG-100'), params: {} }) };
});

const { page } = await import('$app/stores');

const NOW = Date.parse('2026-12-01T13:00:00Z');

const answer = (works: Work[] = [WORK]): WorksResponse => ({
	works,
	source: 'local-agent',
	detail: null,
	fetched_at: '2026-12-01T12:57:00Z'
});

function at(params: Record<string, string>) {
	const path = ['works', params.key, params.repo].filter(Boolean).join('/');
	(page as unknown as Writable<unknown>).set({
		url: new URL(`http://localhost/${path}`),
		params
	});
}

beforeEach(() => {
	at({ key: 'ENG-100' });
	installMemoryStorage();
});

afterEach(() => {
	cleanup();
	vi.unstubAllGlobals();
});

describe('one Work: the gate', () => {
	it('shows a skeleton while Works load', () => {
		const { container } = render(Harness, {
			props: { res: null, status: 'loading', now: NOW }
		});
		expect(container.querySelector('[aria-busy="true"]')).not.toBeNull();
	});

	it('asks once for closed Works when the key is not open, then says it is not there', async () => {
		at({ key: 'ENG-300' });
		let release!: (arrived: boolean) => void;
		const loadClosed = vi.fn(() => new Promise<boolean>((resolve) => (release = resolve)));
		const { container, findByText } = render(Harness, {
			props: { res: answer(), status: 'ready', now: NOW, loadClosed }
		});
		await tick();
		expect(container.querySelector('[aria-busy="true"]')).not.toBeNull();
		expect(loadClosed).toHaveBeenCalledTimes(1);
		release(true);
		expect(await findByText('No Work with the key ENG-300')).toBeTruthy();
		expect(loadClosed).toHaveBeenCalledTimes(1);
	});

	it('says Works could not be loaded when the closed ones did not come', async () => {
		at({ key: 'ENG-300' });
		const loadClosed = vi.fn().mockResolvedValue(false);
		const { findByText } = render(Harness, {
			props: { res: answer(), status: 'ready', now: NOW, loadClosed }
		});
		expect(await findByText('Could not load Works')).toBeTruthy();
		expect(loadClosed).toHaveBeenCalledTimes(1);
	});

	it('asks for the second missing key once the load for the first one fails, and does not stay a skeleton', async () => {
		at({ key: 'ENG-300' });
		const releases: ((arrived: boolean) => void)[] = [];
		const loadClosed = vi.fn(() => new Promise<boolean>((resolve) => releases.push(resolve)));
		const { container, findByText } = render(Harness, {
			props: { res: answer(), status: 'ready', now: NOW, loadClosed }
		});
		await tick();
		expect(loadClosed).toHaveBeenCalledTimes(1);
		at({ key: 'ENG-301' });
		await tick();
		expect(loadClosed).toHaveBeenCalledTimes(1);
		releases[0](false);
		await waitFor(() => expect(loadClosed).toHaveBeenCalledTimes(2));
		expect(container.querySelector('[aria-busy="true"]')).not.toBeNull();
		releases[1](false);
		expect(await findByText('Could not load Works')).toBeTruthy();
	});
});

describe('one Work: the seen mark', () => {
	const seen = () => JSON.parse(localStorage.getItem('karma:works:seen') ?? '{}');

	it('writes nothing while Works load', async () => {
		render(Harness, { props: { res: null, status: 'loading', now: NOW } });
		await tick();
		expect(seen()).toEqual({});
	});

	it('writes nothing when the API did not answer', async () => {
		const { findByText } = render(Harness, { props: { res: null, status: 'down', now: NOW } });
		expect(await findByText('Could not load Works')).toBeTruthy();
		expect(seen()).toEqual({});
	});

	it('writes nothing for a key no Work has', async () => {
		at({ key: 'ENG-999' });
		const { findByText } = render(Harness, {
			props: {
				res: answer(),
				status: 'ready',
				now: NOW,
				loadClosed: vi.fn().mockResolvedValue(true)
			}
		});
		expect(await findByText('No Work with the key ENG-999')).toBeTruthy();
		expect(seen()).toEqual({});
	});

	it('writes once for a Work that is found, however often it is polled', async () => {
		const write = vi.spyOn(MemoryStorage.prototype, 'setItem');
		const { rerender } = render(Harness, {
			props: { res: answer(), status: 'ready', now: NOW }
		});
		await tick();
		await rerender({ res: answer([{ ...WORK }]), status: 'ready', now: NOW + 30_000 });
		await tick();
		await rerender({ res: answer([{ ...WORK }]), status: 'ready', now: NOW + 60_000 });
		await tick();
		expect(write.mock.calls.filter(([name]) => name === 'karma:works:seen')).toHaveLength(1);
		expect(Object.keys(seen())).toEqual(['ENG-100']);
		write.mockRestore();
	});
});

describe('one Work: the panel', () => {
	it('ends its height above the live dock instead of padding its end', () => {
		at({ key: 'ENG-100', repo: 'infra' });
		const { container } = render(Harness, {
			props: { res: answer(), status: 'ready', now: NOW }
		});
		const panel = container.querySelector('aside[data-works-panel]')!;
		expect(panel.className).toContain(
			'min-[1000px]:max-h-[calc(100vh_-_72px_-_44px_-_var(--spacing-5)_-_var(--spacing-3))]'
		);
		expect(panel.className).not.toMatch(/\bpb-|:pb-/);
	});
});

describe('one Work: layer 2', () => {
	it('heads the Work with its lead and the tasks its agents answered', () => {
		const { container, getByRole, getByText } = render(Harness, {
			props: { res: answer(), status: 'ready', now: NOW }
		});
		expect(getByRole('link', { name: 'ENG-100' }).getAttribute('href')).toBe(WORK.url);
		expect(container.textContent).toMatch(/Led by export-lead · idle · 1 of 2 tasks answered/);
		expect(getByText("Each repo's part")).toBeTruthy();
		expect(getByText("Where one repo's change forces another's")).toBeTruthy();
		expect(getByText('Decisions')).toBeTruthy();
		expect(container.querySelector('[data-works-panel]')).toBeNull();
		const need = container.querySelector('[aria-label="Needs you"] a')!;
		expect(need.closest('[data-sveltekit-noscroll]')).not.toBeNull();
	});

	it("does not repeat the Work's key in its items' where lines, and still names their repo", () => {
		const { container } = render(Harness, {
			props: { res: answer(), status: 'ready', now: NOW }
		});
		const wheres = [
			...container.querySelectorAll('[aria-label="Needs you"] [data-need-where]')
		].map((e) => e.textContent);
		expect(wheres).toEqual(['collector · ENG-101 · 3 h ago', 'infra · ENG-104 · 1 h ago']);
		for (const where of wheres) expect(where?.startsWith('ENG-100')).toBe(false);
	});

	it('does not link a url that is not http', () => {
		const work = { ...WORK, url: 'javascript:alert(1)' };
		const { queryByRole } = render(Harness, {
			props: { res: answer([work]), status: 'ready', now: NOW }
		});
		expect(queryByRole('link', { name: 'ENG-100' })).toBeNull();
	});

	it('opens the panel beside a compact map when a repo is chosen', () => {
		at({ key: 'ENG-100', repo: 'infra' });
		const { container, getByRole } = render(Harness, {
			props: { res: answer(), status: 'ready', now: NOW }
		});
		const panel = container.querySelector('aside[data-works-panel]')!;
		expect(panel.textContent).toMatch(/infra in ENG-100/);
		expect(container.querySelector('[data-map-box]')?.getAttribute('data-compact')).toBe(
			'true'
		);
		expect(getByRole('link', { name: 'Back to ENG-100' }).getAttribute('href')).toBe(
			'/works/ENG-100'
		);
	});

	it('says the next steps are unknown only for an open Work with steps', () => {
		const unknown = { ...WORK, next_known: false };
		const first = render(Harness, {
			props: { res: answer([unknown]), status: 'ready', now: NOW }
		});
		expect(first.container.textContent).toMatch(/local-agent did not say which steps are next/);
		cleanup();
		const { container } = render(Harness, {
			props: { res: answer([unrecorded()]), status: 'ready', now: NOW }
		});
		expect(container.textContent).not.toMatch(/did not say which steps are next/);
	});

	it('does not say the next steps are unknown for a Work with only checks recorded', () => {
		const checksOnly = {
			...WORK,
			next_known: false,
			steps: WORK.steps.filter((s) => s.kind === 'check')
		};
		const { container } = render(Harness, {
			props: { res: answer([checksOnly]), status: 'ready', now: NOW }
		});
		expect(container.textContent).not.toMatch(/did not say which steps are next/);
	});

	it('says when a Work was closed', () => {
		const closed = { ...WORK, closed: '2026-11-20' };
		const { getByText } = render(Harness, {
			props: { res: answer([closed]), status: 'ready', now: NOW }
		});
		expect(getByText('Closed 2026-11-20')).toBeTruthy();
	});

	it('says None recorded yet for empty hand-offs and decisions', () => {
		const { getAllByText } = render(Harness, {
			props: { res: answer([unrecorded()]), status: 'ready', now: NOW }
		});
		expect(getAllByText('None recorded yet')).toHaveLength(2);
	});

	it('marks the Work seen, and the next one when only the key changes', async () => {
		render(Harness, {
			props: { res: answer([WORK, { ...WORK, key: 'ENG-200' }]), status: 'ready', now: NOW }
		});
		await tick();
		expect(Object.keys(JSON.parse(localStorage.getItem('karma:works:seen')!))).toEqual([
			'ENG-100'
		]);
		at({ key: 'ENG-200' });
		await waitFor(() =>
			expect(Object.keys(JSON.parse(localStorage.getItem('karma:works:seen')!))).toEqual([
				'ENG-100',
				'ENG-200'
			])
		);
	});
});

describe('one Work: who leads, the sessions and the board', () => {
	const leadLine = (container: HTMLElement) =>
		container.querySelector('header p')!.textContent!.replace(/\s+/g, ' ').trim();
	const NOTE = 'its decisions are not read until it is named';

	function mount(work: Work) {
		at({ key: work.key });
		return render(Harness, { props: { res: answer([work]), status: 'ready', now: NOW } });
	}

	function inOrder(...nodes: (Element | null)[]) {
		for (const node of nodes) expect(node).not.toBeNull();
		for (let i = 1; i < nodes.length; i++) {
			const follows = nodes[i - 1]!.compareDocumentPosition(nodes[i]!);
			expect(follows & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
		}
	}

	it('the lead line names the lead with its state as recorded', () => {
		const { container } = mount(KEPT);
		expect(leadLine(container)).toBe('Led by export-lead · idle');
		cleanup();
		const busy = mount({ ...KEPT, lead_state: 'busy' });
		expect(leadLine(busy.container)).toBe('Led by export-lead · busy');
	});

	it('says "its decisions are not read until it is named" only when lead_reads_decisions is false', () => {
		const first = mount(ONE_REPO);
		expect(leadLine(first.container)).toBe(`Led by sched-night · busy · ${NOTE}`);
		cleanup();
		for (const reads of [true, null] as const) {
			const { container } = mount({ ...KEPT, lead_reads_decisions: reads });
			expect(container.textContent).not.toContain(NOTE);
			cleanup();
		}
		const closed = mount({ ...ONE_REPO, closed: '2026-12-09' });
		expect(closed.container.textContent).not.toContain(NOTE);
	});

	it("a lead the record leaves unnamed reads as its leading session's id, with its state and the note", () => {
		const id8 = IDS.schedNight.slice(0, 8);
		const { container } = mount(UNNAMED_LEAD);
		expect(leadLine(container)).toBe(`Led by ${id8} · busy · ${NOTE}`);
		expect(container.textContent).not.toContain('No lead recorded');
		const leading = container.querySelector(`li[data-session="${IDS.schedNight}"]`)!;
		expect(leading.textContent).toContain('leads now');
		cleanup();
		const ref = { uuid: IDS.schedNight, project_encoded_name: '-Users-sam-sched', title: null };
		const linked = mount({ ...UNNAMED_LEAD, lead_session_ref: ref });
		const lead = linked.container.querySelector('header p a')!;
		expect(lead.textContent).toBe(id8);
		expect(lead.getAttribute('href')).toBe(`/s/${IDS.schedNight}`);
		cleanup();
		const none = mount({
			...UNNAMED_LEAD,
			lead_session: '',
			sessions: [],
			lead_reads_decisions: null
		});
		expect(leadLine(none.container)).toBe('No lead recorded · busy');
	});

	it('draws the sessions strip under the lead line', () => {
		const { container } = mount(KEPT);
		const header = container.querySelector('header')!;
		const strip = header.querySelector('[data-session]')!.closest('ul')!;
		expect(strip.querySelectorAll('[data-session]')).toHaveLength(KEPT.sessions.length);
		inOrder(header.querySelector('p'), strip);
		expect(strip.querySelector('[data-unknown]')?.textContent).toMatch(
			/1 commit with no session found/
		);
		cleanup();
		const noted = mount({ ...KEPT, problems: ['One record could not be read'] });
		const lists = [...noted.container.querySelectorAll('header ul')];
		const problems = lists.find((ul) =>
			ul.textContent!.includes('One record could not be read')
		);
		inOrder(
			noted.container.querySelector('header p'),
			lists.find((ul) => ul.querySelector('[data-session]')) ?? null,
			problems ?? null
		);
	});

	it('draws the board above the map: a row per repo, chips with key and title', () => {
		const { container } = mount(KEPT);
		const board = container.querySelector('table')!;
		const rows = [...board.querySelectorAll('[data-row]')];
		expect(rows.map((r) => r.getAttribute('data-row'))).toEqual([
			'collector',
			'exporter',
			'infra'
		]);
		expect(board.querySelector('caption')?.textContent).toBe('How far each ticket has got');
		const chip = board.querySelector<HTMLElement>('a[data-chip="ENG-101"]')!;
		expect(chip.textContent).toMatch(/ENG-101\s+Emit hourly rollups/);
		expect(chip.closest('[data-sveltekit-noscroll]')).not.toBeNull();
		inOrder(
			container.querySelector('header'),
			container.querySelector('section[aria-labelledby="work-brief-heading"]'),
			board,
			container.querySelector('section[aria-labelledby="work-map-heading"]')
		);
	});

	it("titles the board with a heading before the map's, and the board sits in the section it labels", () => {
		const { container, getByRole } = mount(KEPT);
		const heading = getByRole('heading', { level: 2, name: 'How far each ticket has got' });
		const mapHeading = getByRole('heading', { level: 2, name: "Each repo's part" });
		inOrder(heading, mapHeading);
		const section = heading.closest('section')!;
		expect(section.getAttribute('aria-labelledby')).toBe(heading.id);
		expect(section.contains(container.querySelector('table'))).toBe(true);
		expect(section.hasAttribute('data-sveltekit-noscroll')).toBe(true);
		expect(section.contains(mapHeading)).toBe(false);
	});

	it("a ticket whose branch is in another repo sits in its own repo's row", () => {
		const { container } = mount(KEPT);
		const chipsIn = (repo: string) =>
			[...container.querySelectorAll(`[data-row="${repo}"] [data-chip]`)].map((c) =>
				c.getAttribute('data-chip')
			);
		expect(chipsIn('exporter')).toContain('ENG-104');
		expect(chipsIn('infra')).toEqual([]);
		expect(chipsIn('collector')).toEqual(['ENG-101']);
	});

	it("with a panel open the board's chips show the key only", () => {
		at({ key: 'ENG-100', repo: 'infra' });
		const { container } = render(Harness, {
			props: { res: answer([KEPT]), status: 'ready', now: NOW }
		});
		const chip = container.querySelector('table a[data-chip="ENG-101"]')!;
		expect(chip.textContent!.trim()).toBe('ENG-101');
		expect(container.querySelectorAll('table [data-row]')).toHaveLength(3);
	});

	it("a board row's head links to the repo panel and does not carry data-repo", () => {
		const { container } = mount(KEPT);
		const head = container.querySelector<HTMLAnchorElement>('a[data-board-repo="exporter"]')!;
		expect(head.getAttribute('href')).toBe('/works/ENG-100/exporter');
		expect(head.getAttribute('data-opener')).toBe('board:exporter');
		expect(head.hasAttribute('data-sveltekit-noscroll')).toBe(true);
		expect(head.hasAttribute('data-repo')).toBe(false);
		expect(head.textContent!.trim()).toBe('exporter');
		expect(head.closest('[data-row]')?.getAttribute('data-row')).toBe('exporter');
		expect(head.parentElement!.closest('a')).toBeNull();
		expect(container.querySelectorAll('a[data-repo="exporter"]')).toHaveLength(1);
	});

	it('the map heading is "Each ticket" for a one-repo Work', () => {
		const one = mount(ONE_REPO);
		expect(one.getByRole('heading', { name: 'Each ticket' })).toBeTruthy();
		expect(one.queryByText("Each repo's part")).toBeNull();
		cleanup();
		const bare = mount({ ...ONE_REPO, tickets: [] });
		expect(bare.getByRole('heading', { name: "Each repo's part" })).toBeTruthy();
		cleanup();
		const many = mount(KEPT);
		expect(many.getByRole('heading', { name: "Each repo's part" })).toBeTruthy();
		expect(many.queryByText('Each ticket')).toBeNull();
	});

	it('with a panel open the map heading stays "Each repo\'s part" for a one-repo Work', () => {
		at({ key: 'ENG-140', repo: 'scheduler' });
		const { getByRole, queryByRole } = render(Harness, {
			props: { res: answer([ONE_REPO]), status: 'ready', now: NOW }
		});
		expect(getByRole('heading', { name: "Each repo's part" })).toBeTruthy();
		expect(queryByRole('heading', { name: 'Each ticket' })).toBeNull();
	});

	it('older output: no strip, no decisions warning', () => {
		const { container } = mount({ ...OLDER, sessions: KEPT.sessions, unknown_commits: 2 });
		expect(container.querySelector('[data-session]')).toBeNull();
		expect(container.querySelector('[data-unknown]')).toBeNull();
		expect(container.textContent).not.toContain(NOTE);
		expect(leadLine(container)).toBe('Led by report-lead · idle');
		expect(container.querySelector('table a[data-chip="ENG-121"]')).not.toBeNull();
		cleanup();
		// the note follows the recorded fact, not the read state
		const said = mount({ ...OLDER, lead_reads_decisions: false });
		expect(leadLine(said.container)).toBe(`Led by report-lead · idle · ${NOTE}`);
		expect(said.container.querySelector('[data-session]')).toBeNull();
	});

	it('not read: the board keeps its heading and says "Stages not read" once, with no table', () => {
		const { container, getByRole } = mount(NOT_READ);
		const heading = getByRole('heading', { level: 2, name: 'How far each ticket has got' });
		const section = heading.closest('section')!;
		expect(section.querySelector('table')).toBeNull();
		expect(container.querySelector('table')).toBeNull();
		expect(section.textContent!.match(/Stages not read/g)).toHaveLength(1);
		expect(container.querySelector('[data-chip]')).toBeNull();
		expect(container.querySelector('[data-session]')).toBeNull();
	});

	it('"+N" in a crowded cell goes to that repo\'s panel', () => {
		const { container, getByRole } = mount(manyTickets(KEPT, 'exporter', 8));
		const more = getByRole('link', { name: '2 more tickets, PR' });
		expect(more.textContent!.trim()).toBe('+2');
		expect(more.getAttribute('href')).toBe('/works/ENG-100/exporter');
		expect(more.closest('[data-row]')?.getAttribute('data-row')).toBe('exporter');
		expect(more.className).toContain('min-w-6');
		expect(container.querySelector('a a')).toBeNull();
	});
});
