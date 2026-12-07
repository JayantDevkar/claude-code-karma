import { describe, it, expect, afterEach, vi } from 'vitest';
import { render, cleanup, fireEvent } from '@testing-library/svelte';
import CopyLine from '$lib/components/works/CopyLine.svelte';
import DecisionList from '$lib/components/works/DecisionList.svelte';
import NeedsYou from '$lib/components/works/NeedsYou.svelte';
import StepList from '$lib/components/works/StepList.svelte';
import WorkBrief from '$lib/components/works/WorkBrief.svelte';
import WorkMap from '$lib/components/works/WorkMap.svelte';
import WorkRow from '$lib/components/works/WorkRow.svelte';
import ZoomBar from '$lib/components/works/ZoomBar.svelte';
import { allNeeds, handoffs } from '$lib/utils/works-view';
import { unrecorded, WORK } from './fixtures/works-command-center';
import WorkGateHarness from './fixtures/WorkGateHarness.svelte';

const NOW = Date.parse('2026-12-01T13:00:00Z');

afterEach(cleanup);

describe('ZoomBar', () => {
	it('marks layer 1 and links nothing', () => {
		const { container } = render(ZoomBar, { props: {} });
		expect(container.querySelector('[aria-current="page"]')?.textContent).toMatch(/All work/);
		expect(container.querySelectorAll('a')).toHaveLength(0);
	});
	it('links every layer above the current one', () => {
		const { container } = render(ZoomBar, {
			props: { workKey: 'ENG-100', repo: 'infra', ticket: 'ENG-104' }
		});
		expect([...container.querySelectorAll('a')].map((a) => a.getAttribute('href'))).toEqual([
			'/works',
			'/works/ENG-100',
			'/works/ENG-100/infra'
		]);
		expect(container.querySelector('[aria-current="page"]')?.textContent).toMatch(/ENG-104/);
	});
	it('draws the focus ring inside each link, where the scrolling bar cannot clip it', () => {
		const { container } = render(ZoomBar, {
			props: { workKey: 'ENG-100', repo: 'infra', ticket: 'ENG-104' }
		});
		const links = [...container.querySelectorAll('a')];
		expect(links).toHaveLength(3);
		for (const link of links) {
			expect(link.classList).toContain(
				'focus-visible:[box-shadow:inset_0_0_0_2px_var(--accent)]!'
			);
		}
	});
	it('encodes odd names', () => {
		const { container } = render(ZoomBar, { props: { workKey: 'A B', repo: 'x/y' } });
		expect(container.querySelectorAll('a')[1].getAttribute('href')).toBe('/works/A%20B');
	});
});

describe('NeedsYou', () => {
	const items = allNeeds([WORK]);
	it('says what each item is and links to it', () => {
		const { getAllByRole, getByText, container } = render(NeedsYou, {
			props: { items, scopeLabel: 'all Works', now: NOW }
		});
		expect(getByText('2 in all Works, oldest first')).toBeTruthy();
		expect(getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual([
			'/works/ENG-100/collector/ENG-101',
			'/works/ENG-100/infra/ENG-104'
		]);
		expect(
			[...container.querySelectorAll('[data-need-word]')].map((e) => e.textContent)
		).toEqual(['Decide', 'Approve']);
		expect(container.textContent).toMatch(/3 h/);
	});
	it('shows the command to run, never a button that approves', () => {
		const { getByText, queryByRole } = render(NeedsYou, {
			props: { items: [items[1]], scopeLabel: 'this ticket', now: NOW, expanded: true }
		});
		expect(getByText('local-agent work approve ENG-100 s4')).toBeTruthy();
		expect(queryByRole('button', { name: /approve/i })).toBeNull();
		expect(queryByRole('button', { name: 'Copy command' })).not.toBeNull();
	});
	it('says so when local-agent did not say what is next', () => {
		const { getByText } = render(NeedsYou, {
			props: { items: [], scopeLabel: 'this Work', now: NOW, nextKnown: false }
		});
		expect(
			getByText('local-agent did not say which steps are next, so nothing is listed here.')
		).toBeTruthy();
	});
	it('says some steps may be missing when items are listed and next is unknown', () => {
		const { getByText, queryByText } = render(NeedsYou, {
			props: { items, scopeLabel: 'this Work', now: NOW, nextKnown: false }
		});
		const note = getByText(
			'local-agent did not say which steps are next, so some steps may be missing from this list.'
		);
		expect(note.className).toContain('--warning');
		expect(queryByText(/nothing is listed here/)).toBeNull();
	});
	it('names the one Work whose next steps are unknown, under its items', () => {
		const { getByText, queryByText, getAllByRole } = render(NeedsYou, {
			props: { items, scopeLabel: 'all Works', now: NOW, unknownFor: ['ENG-200'] }
		});
		const note = getByText(
			'local-agent did not say which steps are next for ENG-200, so its steps are not listed here.'
		);
		expect(note.className).toContain('--warning');
		expect(getAllByRole('link')).toHaveLength(2);
		expect(queryByText(/nothing is listed here/)).toBeNull();
	});
	it('names two Works, then three', () => {
		const two = render(NeedsYou, {
			props: { items, scopeLabel: 'all Works', now: NOW, unknownFor: ['ENG-200', 'ENG-300'] }
		});
		expect(
			two.getByText(
				'local-agent did not say which steps are next for ENG-200 and ENG-300, so their steps are not listed here.'
			)
		).toBeTruthy();
		cleanup();
		const three = render(NeedsYou, {
			props: {
				items,
				scopeLabel: 'all Works',
				now: NOW,
				unknownFor: ['ENG-200', 'ENG-300', 'ENG-400']
			}
		});
		expect(
			three.getByText(
				'local-agent did not say which steps are next for ENG-200, ENG-300 and ENG-400, so their steps are not listed here.'
			)
		).toBeTruthy();
	});
	it('still renders the sentence for Works with unknown next steps when there are no items', () => {
		const { getByText, getByRole } = render(NeedsYou, {
			props: { items: [], scopeLabel: 'all Works', now: NOW, unknownFor: ['ENG-200'] }
		});
		expect(
			getByText(
				'local-agent did not say which steps are next for ENG-200, so its steps are not listed here.'
			)
		).toBeTruthy();
		expect(getByRole('heading', { name: 'Needs you' })).toBeTruthy();
	});
	it('renders nothing when nothing needs you', () => {
		const { container } = render(NeedsYou, {
			props: { items: [], scopeLabel: 'this repo', now: NOW }
		});
		expect(container.textContent?.trim()).toBe('');
	});
	it('long text is shown whole, not cut', () => {
		const long = {
			...items[0],
			text: 'x'.repeat(400),
			step: { ...items[0].step!, command: 'c'.repeat(90) }
		};
		const { container } = render(NeedsYou, {
			props: { items: [long], scopeLabel: 'this ticket', now: NOW, expanded: true }
		});
		expect(container.querySelector('[data-need-text]')?.textContent).toHaveLength(400);
		expect(container.querySelector('code')?.textContent).toHaveLength(90);
	});
	it('shows who a drafted message is for, with a copy button for the draft', () => {
		const message = allNeeds([
			{ ...WORK, steps: WORK.steps.map((s) => (s.id === 's5' ? { ...s, ready: true } : s)) }
		]).find((i) => i.step?.id === 's5')!;
		const { getByText, queryByRole } = render(NeedsYou, {
			props: { items: [message], scopeLabel: 'this ticket', now: NOW, expanded: true }
		});
		expect(getByText(/Sam/, { selector: '[data-need-recipient]' })).toBeTruthy();
		expect(getByText(message.step!.draft)).toBeTruthy();
		expect(queryByRole('button', { name: 'Copy draft' })).not.toBeNull();
	});
	it('says when an item has no time on it', () => {
		const undated = { ...items[0], at: '' };
		const { container } = render(NeedsYou, {
			props: { items: [undated], scopeLabel: 'all Works', now: NOW }
		});
		expect(container.textContent).toMatch(/age unknown/);
	});
});

describe('CopyLine', () => {
	it('says when the copy failed', async () => {
		Object.defineProperty(navigator, 'clipboard', {
			value: { writeText: vi.fn().mockRejectedValue(new Error('denied')) },
			configurable: true
		});
		const { getByRole, findByText } = render(CopyLine, {
			props: { text: 'local-agent work approve ENG-100 s4', label: 'command' }
		});
		await fireEvent.click(getByRole('button', { name: 'Copy command' }));
		expect(await findByText('Copy failed')).toBeTruthy();
	});
	it('says when it copied, in a polite live region', async () => {
		const writeText = vi.fn().mockResolvedValue(undefined);
		Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
		const { getByRole, findByText, container } = render(CopyLine, {
			props: { text: 'local-agent work approve ENG-100 s4', label: 'command' }
		});
		await fireEvent.click(getByRole('button', { name: 'Copy command' }));
		expect(writeText).toHaveBeenCalledWith('local-agent work approve ENG-100 s4');
		expect((await findByText('Copied')).closest('[aria-live="polite"]')).not.toBeNull();
		expect(container.querySelectorAll('[aria-live="polite"]')).toHaveLength(1);
	});
});

describe('WorkRow', () => {
	it('sums the Work up in one row', () => {
		const { getByText, container } = render(WorkRow, {
			props: { work: WORK, joined: true, now: NOW, seen: '2026-12-01T11:00:00Z' }
		});
		expect(container.querySelector('a')?.getAttribute('href')).toBe('/works/ENG-100');
		expect(getByText('2 need you')).toBeTruthy();
		expect(getByText('3 PRs open, 1 merged · 1 ticket not started')).toBeTruthy();
		expect(getByText('1 of 2 checks proven')).toBeTruthy();
		expect(getByText('Since you last looked: 1 task, 1 decision, 4 steps')).toBeTruthy();
		expect(
			[...container.querySelectorAll('[data-repo-dot]')].map((d) =>
				d.getAttribute('data-state')
			)
		).toEqual(['needs', 'idle', 'needs', 'working']);
	});
	it('says so when nothing is recorded', () => {
		const { getByText, queryByText } = render(WorkRow, {
			props: { work: unrecorded(), joined: true, now: NOW, seen: '' }
		});
		expect(getByText('No brief recorded yet')).toBeTruthy();
		expect(queryByText(/Since you last looked/)).toBeNull();
		expect(queryByText(/checks proven/)).toBeNull();
	});
	it('names each repo for a screen reader, not by colour alone', () => {
		const { getByText } = render(WorkRow, {
			props: { work: WORK, joined: true, now: NOW, seen: '' }
		});
		expect(getByText('collector: needs you')).toBeTruthy();
		expect(getByText('exporter: working')).toBeTruthy();
		expect(getByText('scheduler: idle')).toBeTruthy();
	});
	it('does not claim PR counts when local-agent was not read', () => {
		const { getByText, queryByText } = render(WorkRow, {
			props: { work: WORK, joined: false, now: NOW, seen: '' }
		});
		expect(getByText('PRs not read')).toBeTruthy();
		expect(queryByText(/PRs open/)).toBeNull();
	});
	it('reads a closed Work as closed, not idle', () => {
		const { getByText, queryByText } = render(WorkRow, {
			props: { work: { ...WORK, closed: '2026-12-01' }, joined: true, now: NOW, seen: '' }
		});
		expect(getByText('Closed')).toBeTruthy();
		expect(queryByText('Idle')).toBeNull();
	});
	it('says the next steps are unknown, not idle, when local-agent did not give them', () => {
		const unknown = {
			...WORK,
			next_known: false,
			steps: WORK.steps.map((s) => ({ ...s, ready: false })),
			peers: WORK.peers.map((p) => ({ ...p, state: 'idle', needs: '' }))
		};
		const { getByText, queryByText, container } = render(WorkRow, {
			props: { work: unknown, joined: true, now: NOW, seen: '' }
		});
		expect(getByText('Next steps unknown')).toBeTruthy();
		expect(queryByText('Idle')).toBeNull();
		expect(container.querySelector('[data-tone="open"]')?.textContent).toBe(
			'Next steps unknown'
		);
	});
	it('says Working before it says the next steps are unknown', () => {
		const unknown = {
			...WORK,
			next_known: false,
			steps: WORK.steps.map((s) => ({ ...s, ready: false }))
		};
		const { getByText, queryByText } = render(WorkRow, {
			props: { work: unknown, joined: true, now: NOW, seen: '' }
		});
		expect(getByText('Working')).toBeTruthy();
		expect(queryByText('Next steps unknown')).toBeNull();
	});
	it('stays Idle when nothing is recorded, since there are no steps to be unknown', () => {
		const { getByText, queryByText } = render(WorkRow, {
			props: {
				work: {
					...unrecorded(),
					peers: unrecorded().peers.map((p) => ({ ...p, state: 'idle' }))
				},
				joined: true,
				now: NOW,
				seen: ''
			}
		});
		expect(getByText('Idle')).toBeTruthy();
		expect(queryByText('Next steps unknown')).toBeNull();
	});
	it('says which one of a single need and a single check it is', () => {
		const one = { ...WORK, steps: WORK.steps.filter((s) => s.id !== 's4' && s.id !== 's7') };
		const { getByText } = render(WorkRow, {
			props: { work: one, joined: true, now: NOW, seen: '' }
		});
		expect(getByText('1 needs you')).toBeTruthy();
		expect(getByText('1 of 1 check proven')).toBeTruthy();
	});
});

describe('WorkGate', () => {
	const gate = (status: string) =>
		render(WorkGateHarness, { props: { status, workKey: 'ENG-999' } });
	it('shows a skeleton while loading, and not "No Work"', () => {
		const { container, queryByText } = gate('loading');
		expect(container.querySelector('[aria-busy="true"]')).not.toBeNull();
		expect(queryByText(/No Work/)).toBeNull();
	});
	it('says the API did not answer', () =>
		expect(gate('down').getByText('Could not load Works')).toBeTruthy());
	it('says the Work is not there and offers the way up', () => {
		const { getByText, container } = gate('missing');
		expect(getByText('No Work with the key ENG-999')).toBeTruthy();
		expect(container.querySelector('a')?.getAttribute('href')).toBe('/works');
	});
	it('renders its children when the Work is there', () =>
		expect(gate('ok').getByText('inside')).toBeTruthy());
});

describe('WorkBrief', () => {
	it('shows before, after and each check with its state', () => {
		const { getByText } = render(WorkBrief, { props: { work: WORK, now: NOW } });
		expect(getByText(/times out and the customer gets nothing/)).toBeTruthy();
		expect(getByText('Not proven yet')).toBeTruthy();
		expect(getByText('Proven')).toBeTruthy();
		expect(getByText('run 4411: same bytes as before')).toBeTruthy();
	});
	it('renders an unrecorded Work', () => {
		const { getByText } = render(WorkBrief, { props: { work: unrecorded(), now: NOW } });
		expect(getByText('No brief recorded yet')).toBeTruthy();
		expect(getByText('No done-when checks recorded yet')).toBeTruthy();
	});
});

describe('WorkMap', () => {
	it('draws a node per repo that links to its panel, and numbers the hand-offs', () => {
		const { container } = render(WorkMap, { props: { work: WORK, joined: true } });
		expect(
			[...container.querySelectorAll('a[data-repo]')].map((a) => a.getAttribute('href'))
		).toEqual([
			'/works/ENG-100/collector',
			'/works/ENG-100/scheduler',
			'/works/ENG-100/infra',
			'/works/ENG-100/exporter'
		]);
		expect(container.querySelectorAll('[data-handoff-n]')).toHaveLength(2);
		expect(container.querySelector('svg[data-map]')?.getAttribute('aria-hidden')).toBe('true');
	});
	it('is a list when there is no flow', () => {
		const { container } = render(WorkMap, { props: { work: unrecorded(), joined: true } });
		expect(container.querySelector('svg[data-map]')).toBeNull();
		expect(container.querySelectorAll('a[data-repo]')).toHaveLength(4);
	});
	it('shrinks its nodes when a panel is open', () => {
		const { container } = render(WorkMap, {
			props: { work: WORK, joined: true, compact: true }
		});
		expect(container.querySelector('[data-map-box]')?.getAttribute('data-compact')).toBe(
			'true'
		);
		expect(container.querySelector('a[data-repo="infra"]')?.textContent).not.toMatch(
			/Provides the bucket/
		);
	});
	it('draws a matched hand-off solid and one not confirmed dashed', () => {
		const { container } = render(WorkMap, { props: { work: WORK, joined: true } });
		expect(
			container.querySelector('[data-route="1"]')?.getAttribute('stroke-dasharray')
		).toBeNull();
		expect(
			container.querySelector('[data-route="2"]')?.getAttribute('stroke-dasharray')
		).toBeTruthy();
	});
	it('runs a hand-off back to a repo with another below it through the gutter, not behind that repo', () => {
		const back = {
			...WORK.steps.find((s) => s.id === 's2')!,
			id: 's11',
			repo: 'exporter',
			to_repo: 'collector'
		};
		const { container } = render(WorkMap, {
			props: { work: { ...WORK, steps: [...WORK.steps, back] }, joined: true }
		});
		expect(container.querySelectorAll('[data-handoff-n]')).toHaveLength(3);
		expect(container.querySelector('[data-route="3"]')?.getAttribute('d')).toMatch(/L 28 86$/);
	});
	const feeding = (feeds: { repo: string; label: string }[]) => ({
		...WORK,
		parts: WORK.parts.map((p) => (p.repo === 'collector' ? { ...p, feeds } : p))
	});
	const feedLines = (container: HTMLElement, repo: string) =>
		[...container.querySelectorAll(`a[data-repo="${repo}"] [data-feed]`)].map((l) => ({
			text: l.textContent?.trim(),
			title: l.getAttribute('title')
		}));
	it('says what a repo feeds inside its node, as text a screen reader reads', () => {
		const { container } = render(WorkMap, { props: { work: WORK, joined: true } });
		expect(feedLines(container, 'collector')).toEqual([
			{ text: '→ exporter: row files', title: '→ exporter: row files' }
		]);
		expect(feedLines(container, 'exporter')).toEqual([]);
		const line = container.querySelector('a[data-repo="collector"] [data-feed]')!;
		expect(line.closest('[aria-hidden="true"]')).toBeNull();
		expect(line.className).toContain('truncate');
	});
	it('draws two feeds between one pair as one arrow, and says both on one line', () => {
		const work = feeding([
			{ repo: 'exporter', label: 'row files' },
			{ repo: 'exporter', label: 'row counts' }
		]);
		const { container } = render(WorkMap, { props: { work, joined: true } });
		expect(container.querySelectorAll('[data-flow]')).toHaveLength(3);
		expect(feedLines(container, 'collector').map((l) => l.text)).toEqual([
			'→ exporter: row files · row counts'
		]);
	});
	it('says the first target of three and how many more, with the rest in the title', () => {
		const work = feeding([
			{ repo: 'exporter', label: 'row files' },
			{ repo: 'scheduler', label: 'run times' },
			{ repo: 'infra', label: 'bucket names' }
		]);
		const { container } = render(WorkMap, { props: { work, joined: true } });
		expect(feedLines(container, 'collector')).toEqual([
			{ text: '→ exporter: row files', title: '→ exporter: row files' },
			{ text: '→ and 2 more', title: '→ scheduler: run times\n→ infra: bucket names' }
		]);
	});
	it('draws no labels on the lines and no feed lines when compact', () => {
		const full = render(WorkMap, { props: { work: WORK, joined: true } });
		expect(full.container.querySelectorAll('[data-flow-label]')).toHaveLength(0);
		expect(full.container.querySelectorAll('svg[data-map] text')).toHaveLength(
			full.container.querySelectorAll('[data-handoff-n] text').length
		);
		expect(full.container.querySelectorAll('[data-map-box] > div > span')).toHaveLength(0);
		cleanup();
		const { container } = render(WorkMap, {
			props: { work: WORK, joined: true, compact: true }
		});
		expect(container.querySelectorAll('[data-flow-label]')).toHaveLength(0);
		expect(container.querySelectorAll('[data-feed]')).toHaveLength(0);
		expect(container.querySelector('a[data-repo="collector"]')?.textContent).not.toMatch(/→/);
	});
	it('takes every colour from a token', () => {
		const { container } = render(WorkMap, { props: { work: WORK, joined: true } });
		expect(container.querySelector('svg[data-map]')?.outerHTML).not.toMatch(
			/#[0-9a-f]{3,8}\b|rgba?\(/i
		);
	});
	it('keeps the scroll when a node opens its panel, and marks the open repo', () => {
		const { container } = render(WorkMap, {
			props: { work: WORK, joined: true, compact: true, activeRepo: 'infra' }
		});
		for (const a of container.querySelectorAll('a[data-repo]')) {
			expect(a.hasAttribute('data-sveltekit-noscroll')).toBe(true);
		}
		expect(container.querySelector('a[data-repo="infra"]')?.getAttribute('aria-current')).toBe(
			'true'
		);
		expect(container.querySelector('a[data-repo="infra"]')?.textContent).toMatch(
			/infra: needs you/
		);
	});
	it('does not count PRs it did not read', () => {
		const { container } = render(WorkMap, { props: { work: WORK, joined: false } });
		expect(container.querySelector('a[data-repo="infra"]')?.textContent).toMatch(
			/2 tickets · PRs not read/
		);
	});
});

describe('StepList', () => {
	it('gives each step its owner, state, evidence and age', () => {
		const { container, getByText } = render(StepList, {
			props: { steps: handoffs(WORK), now: NOW, numbered: true }
		});
		const rows = [...container.querySelectorAll('[data-step]')];
		expect(rows.map((r) => r.getAttribute('data-step'))).toEqual(['s2', 's3']);
		expect(rows.map((r) => r.querySelector('[data-n]')?.textContent?.trim())).toEqual([
			'1',
			'2'
		]);
		expect(rows[0].textContent).toMatch(/collector → exporter/);
		expect(rows[0].textContent).toMatch(/collector agent/);
		expect(rows[0].textContent).toMatch(/3 h/);
		expect(getByText('Matched')).toBeTruthy();
		expect(getByText('Not confirmed')).toBeTruthy();
		expect(getByText('exporter abc1234 reads the new files')).toBeTruthy();
	});
	it('does not ask for anything on a closed Work', () => {
		const ask = WORK.steps.filter((s) => s.id === 's4');
		const open = render(StepList, { props: { steps: ask, now: NOW } });
		expect(open.getByText('Needs you')).toBeTruthy();
		cleanup();
		const { getByText, queryByText } = render(StepList, {
			props: { steps: ask, now: NOW, closed: true }
		});
		expect(getByText('Not done').getAttribute('data-tone')).toBe('idle');
		expect(queryByText('Needs you')).toBeNull();
	});
});

describe('DecisionList', () => {
	it('puts the newest first and marks a replaced decision', () => {
		const { container } = render(DecisionList, {
			props: { decisions: WORK.decisions, all: WORK.decisions, now: NOW }
		});
		expect(
			[...container.querySelectorAll('[data-decision]')].map((r) =>
				r.getAttribute('data-decision')
			)
		).toEqual(['d5', 'd4', 'd3', 'd2', 'd1']);
		expect(container.querySelector('[data-decision="d1"]')?.textContent).toContain(
			'replaced by'
		);
		expect(container.querySelector('[data-decision="d1"]')?.textContent).toContain(
			'One bucket per environment, or one per account?'
		);
		expect(container.querySelector('[data-decision="d1"]')?.textContent).toContain(
			'read from the transcript'
		);
		expect(container.querySelector('[data-decision="d2"]')?.textContent).not.toContain(
			'read from the transcript'
		);
	});
});

describe('ZoomBar inside a Work', () => {
	it('keeps the scroll on links between layers 2 to 4, not on the way out to all work', () => {
		const { container } = render(ZoomBar, {
			props: { workKey: 'ENG-100', repo: 'infra', ticket: 'ENG-104' }
		});
		expect(
			[...container.querySelectorAll('a')].map((a) =>
				a.hasAttribute('data-sveltekit-noscroll')
			)
		).toEqual([false, true, true]);
	});
});
