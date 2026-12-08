import { describe, it, expect, afterEach, vi } from 'vitest';
import { render, cleanup, fireEvent, waitFor } from '@testing-library/svelte';
import ClampText from '$lib/components/works/ClampText.svelte';
import CopyLine from '$lib/components/works/CopyLine.svelte';
import DecisionList from '$lib/components/works/DecisionList.svelte';
import NeedsYou from '$lib/components/works/NeedsYou.svelte';
import RepoPanel from '$lib/components/works/RepoPanel.svelte';
import StepList from '$lib/components/works/StepList.svelte';
import TaskDigest from '$lib/components/works/TaskDigest.svelte';
import TicketPanel from '$lib/components/works/TicketPanel.svelte';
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
	it('a collapsed item is two lines: the text clamped by CSS, the whole of it kept', () => {
		const long = { ...items[0], text: 'Apply the change in dev. '.repeat(30).trim() };
		const { container, getByRole } = render(NeedsYou, {
			props: { items: [long], scopeLabel: 'this Work', now: NOW }
		});
		const text = container.querySelector('[data-need-text]')!;
		expect(text.classList).toContain('line-clamp-2');
		expect(text.classList).not.toContain('whitespace-pre-line');
		expect(text.textContent).toBe(long.text);
		expect(getByRole('link', { name: (name) => name.includes(long.text) })).toBeTruthy();
	});
	it('a collapsed item says its Work, repo, ticket and age', () => {
		const { container } = render(NeedsYou, {
			props: { items, scopeLabel: 'all Works', now: NOW }
		});
		expect(
			[...container.querySelectorAll('[data-need-where]')].map((e) => e.textContent)
		).toEqual([
			'ENG-100 · collector · ENG-101 · 3 h ago',
			'ENG-100 · infra · ENG-104 · 1 h ago'
		]);
	});
	it('a collapsed item leaves the repo and ticket out when it has none', () => {
		const { container } = render(NeedsYou, {
			props: {
				items: [{ ...items[1], repo: '', ticket: '' }],
				scopeLabel: 'this Work',
				now: NOW
			}
		});
		expect(container.querySelector('[data-need-where]')?.textContent).toBe('ENG-100 · 1 h ago');
	});
	it('puts the word and where on the first line and the text under them, in both forms', () => {
		for (const expanded of [false, true]) {
			const { container } = render(NeedsYou, {
				props: { items: [items[1]], scopeLabel: 'this Work', now: NOW, expanded }
			});
			const word = container.querySelector('[data-need-word]')!;
			const where = container.querySelector('[data-need-where]')!;
			const text = container.querySelector('[data-need-text]')!;
			expect(word.parentElement).toBe(where.parentElement);
			expect(
				word.compareDocumentPosition(where) & Node.DOCUMENT_POSITION_FOLLOWING
			).toBeTruthy();
			expect(
				where.compareDocumentPosition(text) & Node.DOCUMENT_POSITION_FOLLOWING
			).toBeTruthy();
			expect(text.closest('[data-need-head]')).toBeNull();
			cleanup();
		}
	});
	it('leaves out of the where line what the panel already says', () => {
		const answer = { ...items[1], word: 'Answer', ticket: '', from: 'agent' as const };
		const repo = render(NeedsYou, {
			props: {
				items: [items[1], answer],
				scopeLabel: 'infra',
				now: NOW,
				expanded: true,
				here: '/works/ENG-100/infra'
			}
		});
		expect(
			[...repo.container.querySelectorAll('[data-need-where]')].map((e) => e.textContent)
		).toEqual(['ENG-104 · 1 h ago', '1 h ago']);
		cleanup();
		const ticket = render(NeedsYou, {
			props: {
				items: [items[1]],
				scopeLabel: 'this ticket',
				now: NOW,
				expanded: true,
				here: '/works/ENG-100/infra/ENG-104'
			}
		});
		expect(ticket.container.querySelector('[data-need-where]')?.textContent).toBe('1 h ago');
	});
	it('offers a link to the ticket or repo an expanded item belongs to, unless the page is it', () => {
		const answer = {
			...items[1],
			word: 'Answer',
			ticket: '',
			href: '/works/ENG-100/infra',
			from: 'agent' as const
		};
		const repo = render(NeedsYou, {
			props: {
				items: [items[1], answer],
				scopeLabel: 'infra',
				now: NOW,
				expanded: true,
				here: '/works/ENG-100/infra'
			}
		});
		const links = [...repo.container.querySelectorAll('a[data-need-open]')];
		expect(links.map((a) => [a.textContent?.trim(), a.getAttribute('href')])).toEqual([
			['Open ENG-104', '/works/ENG-100/infra/ENG-104']
		]);
		expect(links[0].classList).toContain('min-h-11');
		cleanup();
		const work = render(NeedsYou, {
			props: {
				items: [answer],
				scopeLabel: 'this Work',
				now: NOW,
				expanded: true,
				here: '/works/ENG-100/scheduler'
			}
		});
		expect(work.container.querySelector('a[data-need-open]')?.textContent?.trim()).toBe(
			'Open infra'
		);
		cleanup();
		const ticket = render(NeedsYou, {
			props: {
				items: [items[1]],
				scopeLabel: 'this ticket',
				now: NOW,
				expanded: true,
				here: '/works/ENG-100/infra/ENG-104'
			}
		});
		expect(ticket.container.querySelector('a[data-need-open]')).toBeNull();
	});
	it('says once that hand-backs and choices come from replies, and only when one is listed', () => {
		const w = unrecorded();
		w.tasks = [{ ...WORK.tasks[0], ready_for_you: 'Apply the change in dev.' }];
		const replies = allNeeds([w]);
		const { getByText, container } = render(NeedsYou, {
			props: { items: replies, scopeLabel: 'all Works', now: NOW }
		});
		const note = getByText(
			"Handed back and Left to you come from agents' replies. They stay listed until steps are recorded."
		);
		expect(note.className).toContain('--text-muted');
		expect(
			[...container.querySelectorAll('[data-need-word]')].map((e) => e.textContent)
		).toEqual(['Handed back', 'Left to you']);
		for (const pill of container.querySelectorAll('[data-need-word]')) {
			expect(pill.className).toContain('--accent');
		}
		cleanup();
		const steps = render(NeedsYou, { props: { items, scopeLabel: 'all Works', now: NOW } });
		expect(steps.queryByText(/come from agents' replies/)).toBeNull();
	});
	it('folds a long expanded text to six lines, with the whole text kept', async () => {
		const long = { ...items[0], text: 'Apply the change in dev. '.repeat(30).trim() };
		const { container, getByRole } = render(NeedsYou, {
			props: { items: [long], scopeLabel: 'this ticket', now: NOW, expanded: true }
		});
		const text = container.querySelector('[data-need-text]')!;
		expect(text.textContent).toBe(long.text);
		expect(text.getAttribute('style')).toContain('--lines: 6');
		expect(text.classList).toContain('clamp');
		const more = getByRole('button', { name: 'Show all' });
		await fireEvent.click(more);
		expect(more.getAttribute('aria-expanded')).toBe('true');
		expect(text.classList).not.toContain('clamp');
	});
	it('an expanded item keeps its line breaks and is not clamped', () => {
		const { container } = render(NeedsYou, {
			props: { items: [items[0]], scopeLabel: 'this ticket', now: NOW, expanded: true }
		});
		const text = container.querySelector('[data-need-text]')!;
		expect(text.classList).toContain('whitespace-pre-line');
		expect(text.classList).not.toContain('line-clamp-2');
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
		expect(getByText('3 PRs open, 1 merged · 1 ticket with no branch yet')).toBeTruthy();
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
		expect(getByText('scheduler: stopped')).toBeTruthy();
	});
	it('says when part of the record could not be read, in amber words', () => {
		const { getByText } = render(WorkRow, {
			props: {
				work: { ...WORK, problems: ['1 step in the record could not be read', 'x'] },
				joined: true,
				now: NOW,
				seen: ''
			}
		});
		const line = getByText('Record partly unreadable (2)');
		expect(line.className).toContain('--warning');
	});
	it('says nothing about the record when all of it was read', () => {
		const { queryByText } = render(WorkRow, {
			props: { work: WORK, joined: true, now: NOW, seen: '' }
		});
		expect(queryByText(/Record partly unreadable/)).toBeNull();
	});
	it('counts tickets with no branch only when branches were read', () => {
		const tickets = WORK.tickets.map((t) => ({ ...t, branches: [] }));
		const { getByText } = render(WorkRow, {
			props: { work: { ...WORK, tickets }, joined: true, now: NOW, seen: '' }
		});
		expect(getByText('0 PRs open, 0 merged · 5 tickets with no branch yet')).toBeTruthy();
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
	it('stays Idle when only checks are recorded, since checks are not steps to take', () => {
		const checksOnly = {
			...WORK,
			next_known: false,
			steps: WORK.steps.filter((s) => s.kind === 'check'),
			tasks: WORK.tasks.map((t) => ({ ...t, open: [] })),
			peers: WORK.peers.map((p) => ({ ...p, state: 'idle', needs: '' }))
		};
		const { getByText, queryByText } = render(WorkRow, {
			props: { work: checksOnly, joined: true, now: NOW, seen: '' }
		});
		expect(getByText('Idle')).toBeTruthy();
		expect(queryByText('Next steps unknown')).toBeNull();
	});
	const withRepos = (names: string[]) => ({
		...WORK,
		parts: [...WORK.parts, ...names.map((repo) => ({ repo, part: 'Does its part', feeds: [] }))]
	});
	const strip = (work: typeof WORK) =>
		render(WorkRow, { props: { work, joined: true, now: NOW, seen: '' } });
	it('shows the four repos of the fixture and no more mark', () => {
		const { container, queryByText } = strip(WORK);
		expect(container.querySelectorAll('[data-repo-dot]')).toHaveLength(4);
		expect(container.querySelector('[data-repo-more]')).toBeNull();
		expect(queryByText(/^\+\d/)).toBeNull();
	});
	it('shows five repos, all of them', () => {
		const { container } = strip(withRepos(['billing']));
		expect(container.querySelectorAll('[data-repo-dot]')).toHaveLength(5);
		expect(container.querySelector('[data-repo-more]')).toBeNull();
	});
	it('shows the first four of seven repos and counts the rest, naming them for a screen reader', () => {
		const { container, getByText } = strip(withRepos(['billing', 'search', 'mailer']));
		expect(container.querySelectorAll('[data-repo-dot]')).toHaveLength(4);
		expect(getByText('+3')).toBeTruthy();
		expect(container.querySelector('[data-repo-more] .sr-only')?.textContent).toBe(
			'3 more repos: billing, search, mailer'
		);
	});
	it('counts the rest as +2 for six repos', () => {
		const { container, getByText } = strip(withRepos(['billing', 'search']));
		expect(container.querySelectorAll('[data-repo-dot]')).toHaveLength(4);
		expect(getByText('+2')).toBeTruthy();
	});
	it('keeps the strip on one line; a name may take two lines, with the full name in its title', () => {
		const { container } = strip(WORK);
		const list = container.querySelector('[data-repo-strip]')!;
		expect(list.classList).toContain('flex-nowrap');
		expect(list.classList).not.toContain('flex-wrap');
		const name = list.querySelector('[title="collector"]')!;
		expect(name.classList).toContain('line-clamp-2');
		expect(name.classList).not.toContain('truncate');
		expect(name.textContent).toBe('collector');
	});
	it('draws a line only between two repo marks that are both shown', () => {
		const { container } = strip(withRepos(['billing', 'search', 'mailer']));
		const marks = [...container.querySelectorAll('[data-repo-strip] > li')].filter((li) =>
			li.querySelector('[data-repo-dot]')
		);
		expect(marks.map((li) => li.querySelectorAll('[data-repo-line]').length)).toEqual([
			1, 2, 2, 1
		]);
		expect(container.querySelector('[data-repo-more] [data-repo-line]')).toBeNull();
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
	it("reads a stopped agent's repo as Stopped, at both sizes", () => {
		const full = render(WorkMap, { props: { work: WORK, joined: true } });
		const node = full.container.querySelector('a[data-repo="scheduler"]')!;
		expect(node.querySelector('[data-tone]')?.textContent).toBe('Stopped');
		cleanup();
		const compact = render(WorkMap, { props: { work: WORK, joined: true, compact: true } });
		expect(compact.container.querySelector('a[data-repo="scheduler"]')?.textContent).toMatch(
			/scheduler: stopped/
		);
	});
	it('draws flow arrows in a token that stands out from the page, thinner than hand-offs', () => {
		const { container } = render(WorkMap, { props: { work: WORK, joined: true } });
		const flows = [...container.querySelectorAll('path[data-flow]')];
		const heads = [...container.querySelectorAll('path[data-flow-head]')];
		expect([flows.length, heads.length]).toEqual([3, 3]);
		for (const f of flows) {
			expect(f.getAttribute('style')).toMatch(/stroke: var\(--text-muted\)/);
			expect(f.getAttribute('stroke-width')).toBe('1.5');
		}
		for (const head of heads) {
			expect(head.getAttribute('style')).toMatch(/fill: var\(--text-muted\)/);
		}
		for (const r of container.querySelectorAll('path[data-route]')) {
			expect(r.getAttribute('stroke-width')).toBe('2');
		}
	});
	it('sizes full cards to their content in a list, and fixes their height only on the map', () => {
		const list = render(WorkMap, { props: { work: unrecorded(), joined: true } });
		for (const li of list.container.querySelectorAll('ul[aria-label="Repos"] > li')) {
			expect((li as HTMLElement).style.height).toBe('');
			expect(li.querySelector('a[data-repo]')?.classList).not.toContain('h-full');
		}
		cleanup();
		const map = render(WorkMap, { props: { work: WORK, joined: true } });
		for (const li of map.container.querySelectorAll('ul[aria-label="Repos"] > li')) {
			expect((li as HTMLElement).style.height).toBe('136px');
		}
	});
	it('lets a compact repo name take two lines before it is cut, with the whole name in its title', () => {
		const { container } = render(WorkMap, {
			props: { work: WORK, joined: true, compact: true }
		});
		const name = container.querySelector('a[data-repo="collector"] [title="collector"]')!;
		expect(name.classList).toContain('line-clamp-2');
		expect(name.classList).not.toContain('truncate');
		expect(name.textContent).toBe('collector');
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
		).toEqual(['d5', 'd4', 'd3', 'd1']);
		expect(container.querySelector('[data-decision="d1"]')?.textContent).toContain(
			'replaced by'
		);
		expect(container.querySelector('[data-decision="d1"]')?.textContent).toContain(
			'One bucket per environment, or one per account?'
		);
		expect(container.querySelector('[data-decision="d1"]')?.textContent).toContain(
			'read from the transcript'
		);
		expect(container.querySelector('[data-decision="d3"]')?.textContent).not.toContain(
			'read from the transcript'
		);
		expect(
			[...container.querySelectorAll('[data-decision-derived]')].map((e) =>
				e.closest('[data-decision]')?.getAttribute('data-decision')
			)
		).toEqual(['d1']);
		expect(container.textContent).not.toContain('All read from the transcripts');
	});
	it('says once, above the rows, when every decision was read from a transcript', () => {
		const derived = WORK.decisions.map((d) => ({ ...d, derived: true }));
		const { container, getByText } = render(DecisionList, {
			props: { decisions: derived, all: derived, now: NOW }
		});
		const once = getByText('All read from the transcripts');
		expect(once.className).toContain('--text-muted');
		expect(
			once.compareDocumentPosition(container.querySelector('[data-decision]')!) &
				Node.DOCUMENT_POSITION_FOLLOWING
		).toBeTruthy();
		expect(container.querySelectorAll('[data-decision-derived]')).toHaveLength(0);
		expect(container.querySelectorAll('[data-decision]')).toHaveLength(4);
	});
});

describe('DecisionList, a long list', () => {
	const many = Array.from({ length: 12 }, (_, i) => ({
		...WORK.decisions[0],
		id: `x${i}`,
		kind: 'choice',
		replaces: '',
		question: '',
		at: `2026-12-01T10:${String(i).padStart(2, '0')}:00Z`,
		text: `Decision ${i}`
	}));
	const ids = (container: HTMLElement) =>
		[...container.querySelectorAll('[data-decision]')].map((r) =>
			r.getAttribute('data-decision')
		);
	it('shows the newest eight and offers the rest', async () => {
		const { container, getByRole } = render(DecisionList, {
			props: { decisions: many, all: many, now: NOW }
		});
		expect(ids(container)).toEqual(['x11', 'x10', 'x9', 'x8', 'x7', 'x6', 'x5', 'x4']);
		const button = getByRole('button', { name: 'Show all 12 decisions' });
		expect(button.getAttribute('aria-expanded')).toBe('false');
		await fireEvent.click(button);
		expect(container.querySelectorAll('[data-decision]')).toHaveLength(12);
		expect(button.getAttribute('aria-expanded')).toBe('true');
		await fireEvent.click(button);
		expect(container.querySelectorAll('[data-decision]')).toHaveLength(8);
	});
	it('has no button when the list fits', () => {
		const { queryByRole } = render(DecisionList, {
			props: { decisions: many.slice(0, 8), all: many, now: NOW }
		});
		expect(queryByRole('button')).toBeNull();
	});
	it('takes its limit from a prop', () => {
		const { container, getByRole } = render(DecisionList, {
			props: { decisions: many, all: many, now: NOW, limit: 3 }
		});
		expect(ids(container)).toEqual(['x11', 'x10', 'x9']);
		expect(getByRole('button', { name: 'Show all 12 decisions' })).toBeTruthy();
	});
	it('counts only the decisions that are not rules, on a button tall enough to press', () => {
		const list = [...many.slice(0, 3).map((d) => ({ ...d, kind: 'rule' })), ...many.slice(3)];
		const { getByRole, container } = render(DecisionList, {
			props: { decisions: list, all: list, now: NOW }
		});
		expect(getByRole('button', { name: 'Show all 9 decisions' }).classList).toContain(
			'min-h-11'
		);
		expect(ids(container)).toEqual(['x11', 'x10', 'x9', 'x8', 'x7', 'x6', 'x5', 'x4']);
	});
	it('does nothing on Esc, which the page uses to go up a layer', async () => {
		const { getByRole } = render(DecisionList, {
			props: { decisions: many, all: many, now: NOW }
		});
		const button = getByRole('button', { name: 'Show all 12 decisions' });
		const seen = vi.fn((e: KeyboardEvent) => e.defaultPrevented);
		window.addEventListener('keydown', seen);
		await fireEvent.keyDown(button, { key: 'Escape' });
		window.removeEventListener('keydown', seen);
		expect(seen).toHaveReturnedWith(false);
		expect(button.getAttribute('aria-expanded')).toBe('false');
	});
});

describe('DecisionList, rules and questions', () => {
	const ids = (container: HTMLElement) =>
		[...container.querySelectorAll('[data-decision]')].map((r) =>
			r.getAttribute('data-decision')
		);
	it('folds the rules given to agents away until asked', async () => {
		const { container, getByRole, queryByRole } = render(DecisionList, {
			props: { decisions: WORK.decisions, all: WORK.decisions, now: NOW }
		});
		expect(ids(container)).not.toContain('d2');
		expect(queryByRole('button', { name: /Show all/ })).toBeNull();
		const fold = getByRole('button', { name: '1 rule given to agents' });
		expect(fold.getAttribute('aria-expanded')).toBe('false');
		expect(fold.classList).toContain('min-h-11');
		await fireEvent.click(fold);
		expect(fold.getAttribute('aria-expanded')).toBe('true');
		expect(container.querySelector('[data-decision="d2"]')?.textContent).toContain(
			'Nothing in prod until the dev export matches.'
		);
		await fireEvent.click(fold);
		expect(ids(container)).not.toContain('d2');
	});
	it('says how many rules, and has no fold when there are none', () => {
		const rules = [1, 2, 3].map((n) => ({ ...WORK.decisions[1], id: `r${n}` }));
		const some = render(DecisionList, {
			props: { decisions: [...WORK.decisions, ...rules], all: WORK.decisions, now: NOW }
		});
		expect(some.getByRole('button', { name: '4 rules given to agents' })).toBeTruthy();
		cleanup();
		const none = render(DecisionList, {
			props: {
				decisions: WORK.decisions.filter((d) => d.kind !== 'rule'),
				all: WORK.decisions,
				now: NOW
			}
		});
		expect(none.queryByRole('button', { name: /rule/ })).toBeNull();
	});
	it('still has the fold when every decision is a rule', async () => {
		const only = WORK.decisions.filter((d) => d.kind === 'rule');
		const { container, getByRole } = render(DecisionList, {
			props: { decisions: only, all: only, now: NOW }
		});
		expect(ids(container)).toEqual([]);
		await fireEvent.click(getByRole('button', { name: '1 rule given to agents' }));
		expect(ids(container)).toEqual(['d2']);
	});
	it('finds the decision that replaces a listed one even when that one is folded away', () => {
		const rule = {
			...WORK.decisions[1],
			id: 'r1',
			replaces: 'd3',
			text: 'Use one file per run.'
		};
		const { container } = render(DecisionList, {
			props: {
				decisions: WORK.decisions.filter((d) => d.kind !== 'rule'),
				all: [...WORK.decisions, rule],
				now: NOW
			}
		});
		expect(ids(container)).not.toContain('r1');
		expect(container.querySelector('[data-decision="d3"]')?.textContent).toContain(
			'replaced by Use one file per run.'
		);
	});
	it('clamps a question to two lines with the whole question in its title, and not the row', () => {
		const question = 'Which bucket should the large exports go to? '.repeat(8).trim();
		const decisions = [{ ...WORK.decisions[0], question, text: 'Per account, one each.' }];
		const { container } = render(DecisionList, {
			props: { decisions, all: decisions, now: NOW }
		});
		const q = container.querySelector('[data-decision-question]')!;
		expect(q.classList).toContain('line-clamp-2');
		expect(q.getAttribute('title')).toBe(question);
		expect(q.textContent?.trim()).toBe(question);
		expect(container.querySelectorAll('[data-decision] .line-clamp-2')).toHaveLength(1);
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

describe('RepoPanel', () => {
	const panel = (repo: string, work = WORK, joined = true) =>
		render(RepoPanel, { props: { work, repo, joined, now: NOW } });
	it('shows the repo part, tickets, steps and agent', () => {
		const { getByText, container } = panel('infra');
		expect(getByText('Provides the bucket and the job')).toBeTruthy();
		expect(
			[...container.querySelectorAll('a[data-ticket]')].map((a) => a.getAttribute('href'))
		).toEqual(['/works/ENG-100/infra/ENG-104', '/works/ENG-100/infra/ENG-105']);
		expect(container.textContent).toMatch(/PR #230 open/);
		expect(container.textContent).toMatch(/No branch yet/);
		expect(container.textContent).not.toMatch(/Not started/);
		expect(getByText('local-agent work approve ENG-100 s4')).toBeTruthy();
		expect(getByText('The job is renamed export-large')).toBeTruthy();
		expect(container.querySelector('a[data-session]')?.getAttribute('href')).toBe(
			'/s/44444444-2222-3333-4444-555555555555'
		);
	});
	it('names an agent karma has not indexed without linking it', () => {
		const { container } = panel('collector');
		expect(container.querySelector('a[data-session]')).toBeNull();
		expect(container.textContent).toMatch(/eng-100-collector/);
	});
	it('gives the agent routine one grey line', () =>
		expect(panel('exporter').container.textContent).toMatch(/look 12 · change 5/));
	it('says what a waiting agent waits on, and since when', () => {
		const peers = WORK.peers.map((p) =>
			p.repo === 'exporter'
				? {
						...p,
						routine: [
							{
								name: 'prove',
								state: 'waiting',
								count: 1,
								at: '',
								on: 'build',
								since: '2026-12-01T12:40:00Z'
							}
						]
					}
				: p
		);
		expect(panel('exporter', { ...WORK, peers }).container.textContent).toMatch(
			/waiting on build · 20 min/
		);
	});
	it('does not say a ticket has no branch without the joined view', () => {
		expect(panel('infra', WORK, false).container.textContent).not.toMatch(/No branch yet/);
	});
	it('falls back to what the agent last said when no steps are recorded', () => {
		const w = unrecorded();
		w.peers = w.peers.map((p) =>
			p.repo === 'collector'
				? {
						...p,
						state: 'blocked',
						needs: 'Which bucket do I read?',
						asked: 'Write row files per account',
						replied: 'BLOCKED: need the bucket name'
					}
				: p
		);
		const { container } = panel('collector', w);
		expect(container.textContent).toMatch(/Which bucket do I read\?/);
		expect(container.textContent).toMatch(/BLOCKED: need the bucket name/);
		expect(container.textContent).toMatch(/Not recorded yet: next steps, hand-offs, decisions/);
	});
	it('unknown repo', () =>
		expect(panel('ghost').getByText('ENG-100 has no repo called ghost')).toBeTruthy());
});

describe('RepoPanel, layout and rules', () => {
	const panel = (repo: string, work = WORK, joined = true) =>
		render(RepoPanel, { props: { work, repo, joined, now: NOW } });
	const flat = (el: Element | null | undefined) => el?.textContent?.replace(/\s+/g, ' ').trim();
	const withPeer = (repo: string, over: Partial<(typeof WORK.peers)[number]>) => ({
		...WORK,
		peers: WORK.peers.map((p) => (p.repo === repo ? { ...p, ...over } : p))
	});
	const stepIds = (el: Element) =>
		[...el.querySelectorAll('[data-step]')].map((li) => li.getAttribute('data-step'));

	it('leads with the repo name in the first heading, which can take focus', () => {
		const first = panel('infra').container.querySelector('h1, h2')!;
		expect(first.tagName).toBe('H2');
		expect(first.getAttribute('tabindex')).toBe('-1');
		expect(flat(first)).toBe('infra in ENG-100');
	});
	it('puts the same focusable heading on the message for an unknown repo', () => {
		const first = panel('ghost').container.querySelector('h1, h2')!;
		expect(first.getAttribute('tabindex')).toBe('-1');
		expect(flat(first)).toBe('ENG-100 has no repo called ghost');
	});
	it('keeps its sections in order', () => {
		const { container } = panel('infra');
		expect([...container.querySelectorAll('h2')].map(flat)).toEqual([
			'infra in ENG-100',
			'Needs you',
			'Latest task',
			'Next steps',
			'Tickets',
			'Hand-offs that touch this repo',
			'The agent'
		]);
	});
	it('keeps every section in order when a repo has them all', () => {
		const decisions = [...WORK.decisions, { ...WORK.decisions[3], id: 'x1', repo: 'infra' }];
		const earlier = {
			...WORK.tasks[1],
			id: 't3',
			ticket: '',
			asked_at: '2026-12-01T10:00:00Z'
		};
		const tasks = [...WORK.tasks, earlier];
		const { container } = panel('infra', { ...WORK, decisions, tasks });
		expect([...container.querySelectorAll('h2')].map(flat)).toEqual([
			'infra in ENG-100',
			'Needs you',
			'Latest task',
			'Next steps',
			'Tickets',
			'Tasks with no ticket',
			'Hand-offs that touch this repo',
			'Decisions',
			'The agent'
		]);
	});
	it('says when no part is recorded', () => {
		expect(
			panel('infra', { ...WORK, parts: [] }).getByText('No part recorded yet')
		).toBeTruthy();
	});
	it('lists the unsettled steps of the repo, ready ones first, and leaves out settled steps and checks', () => {
		const steps = [
			...WORK.steps,
			{ ...WORK.steps[6], id: 's11', repo: 'infra' },
			{ ...WORK.steps[3], id: 's12', text: 'Ready, but recorded last' }
		];
		const { container } = panel('infra', { ...WORK, steps });
		const next = container.querySelector('[aria-labelledby="repo-steps-heading"]')!;
		expect(stepIds(next)).toEqual(['s4', 's12', 's5', 's10']);
	});
	it('says nothing is waiting when every recorded step is settled', () => {
		const steps = WORK.steps.filter((s) => s.id === 's1');
		expect(panel('infra', { ...WORK, steps }).container.textContent).toMatch(
			/No steps waiting/
		);
	});
	it('counts only checks as no steps, and still falls back to what the agent said', () => {
		const steps = [{ ...WORK.steps[6], id: 's11', repo: 'infra' }];
		const base = withPeer('infra', { asked: 'Add the bucket', replied: 'DONE: bucket added' });
		const { container } = panel('infra', { ...base, steps });
		expect(container.textContent).toMatch(/Not recorded yet: next steps/);
		expect(container.textContent).toMatch(/Add the bucket/);
		expect(container.textContent).toMatch(/DONE: bucket added/);
	});
	it('leaves out what the agent last said once steps are recorded', () => {
		const { container } = panel('infra', withPeer('infra', { asked: 'Add the bucket' }));
		expect(container.textContent).not.toMatch(/Add the bucket/);
	});
	it('says who asked and how long ago, and that nobody replied yet', () => {
		const base = unrecorded();
		const peers = base.peers.map((p) =>
			p.repo === 'collector'
				? {
						...p,
						asked: 'Write row files',
						asked_by: 'export-lead',
						asked_at: '2026-12-01T11:00:00Z'
					}
				: p
		);
		const { container } = panel('collector', { ...base, peers });
		expect(container.textContent).toMatch(/export-lead/);
		expect(container.textContent).toMatch(/2 h ago/);
		expect(container.textContent).toMatch(/No reply yet/);
	});
	it('shows hand-offs from and to the repo', () => {
		const handoffIds = (repo: string) =>
			stepIds(panel(repo).container).filter((id) => id === 's2' || id === 's3');
		expect(handoffIds('collector')).toEqual(['s2']);
		expect(handoffIds('exporter')).toEqual(['s2']);
		expect(handoffIds('scheduler')).toEqual(['s3']);
	});
	it('leaves out the hand-offs section, and names it, when no hand-off touches the repo', () => {
		const steps = WORK.steps.filter((s) => s.kind !== 'handoff');
		const { container, getByText } = panel('infra', { ...WORK, steps });
		expect(container.querySelector('[aria-labelledby="repo-handoffs-heading"]')).toBeNull();
		expect(getByText('Not recorded yet: hand-offs, decisions')).toBeTruthy();
	});
	it("shows only the repo's own decisions", () => {
		const { container } = panel('exporter');
		expect(
			[...container.querySelectorAll('[data-decision]')].map((li) =>
				li.getAttribute('data-decision')
			)
		).toEqual(['d4']);
	});
	it('folds a long list of decisions after five', () => {
		const decisions = Array.from({ length: 7 }, (_, i) => ({
			...WORK.decisions[3],
			id: `x${i}`,
			repo: 'infra',
			text: `Call ${i}`
		}));
		const { container, getByText } = panel('infra', { ...WORK, decisions });
		expect(container.querySelectorAll('[data-decision]')).toHaveLength(5);
		expect(getByText('Show all 7 decisions')).toBeTruthy();
	});
	it('keeps the window still when a ticket opens, but not when the session does', () => {
		const { container } = panel('infra');
		const tickets = [...container.querySelectorAll('a[data-ticket]')];
		expect(tickets).toHaveLength(2);
		for (const a of tickets) expect(a.hasAttribute('data-sveltekit-noscroll')).toBe(true);
		const session = container.querySelector('a[data-session]')!;
		expect(session.hasAttribute('data-sveltekit-noscroll')).toBe(false);
	});
	it('asks nothing of you in a closed Work', () => {
		const { container } = panel('infra', { ...WORK, closed: '2026-12-05' });
		expect(container.querySelector('[aria-label="Needs you"]')).toBeNull();
		expect(container.textContent).toMatch(/Not done/);
		expect(container.textContent).not.toMatch(/Needs you/);
	});
	it('says the next steps are unknown, as layer 2 does', () => {
		expect(panel('infra', { ...WORK, next_known: false }).container.textContent).toMatch(
			/local-agent did not say which steps are next/
		);
	});
	it('shows a short worktree name, a linked mark and a missing-branch warning', () => {
		const tickets = WORK.tickets.map((t) =>
			t.key === 'ENG-104'
				? {
						...t,
						branches: [
							{ ...t.branches[0], where: '~/work/infra-sam-eng-104-bucket (clean)' },
							{
								name: 'sam/eng-104-extra',
								repo: 'infra',
								where: 'no such branch in worker',
								pr: '',
								linked: true,
								stages: []
							}
						]
					}
				: t
		);
		const { container } = panel('infra', { ...WORK, tickets });
		expect(container.textContent).toMatch(/infra-sam-eng-104-bucket \(clean\)/);
		expect(container.textContent).not.toMatch(/~\/work/);
		expect(container.textContent).toMatch(/no such branch in worker/);
		expect(container.textContent).toMatch(/linked/);
	});
	it('shows hand-linked branches, and says branches were not read, without the joined view', () => {
		const tickets = WORK.tickets.map((t) =>
			t.key === 'ENG-105'
				? { ...t, links: [{ repo: 'infra', branch: 'sam/eng-105-memory' }] }
				: { ...t, branches: [] }
		);
		const { container } = panel('infra', { ...WORK, tickets }, false);
		expect(container.textContent).toMatch(/sam\/eng-105-memory/);
		expect(container.textContent).toMatch(/Branches not read/);
	});
	it('says when the repo has no agent', () => {
		const peers = WORK.peers.filter((p) => p.repo !== 'scheduler');
		expect(panel('scheduler', { ...WORK, peers }).container.textContent).toMatch(
			/No agent: the lead works here/
		);
	});
	it('says agents were not read, not that the lead works here, without the joined view', () => {
		const peers = WORK.peers.filter((p) => p.repo !== 'scheduler');
		const { container } = panel('scheduler', { ...WORK, peers }, false);
		expect(container.textContent).toMatch(/Agents not read/);
		expect(container.textContent).not.toMatch(/the lead works here/);
	});
	it('does not say a routine waits when none does', () => {
		expect(panel('exporter').container.textContent).not.toMatch(/waiting on/);
	});
	const agentChip = (el: HTMLElement) =>
		el.querySelector('[aria-labelledby="repo-agent-heading"] [data-tone]')!;
	it('reads a stopped agent as Stopped, the word the row and the map use', () => {
		const chip = agentChip(panel('scheduler').container);
		expect([chip.textContent, chip.getAttribute('data-tone')]).toEqual(['Stopped', 'idle']);
	});
	it('reads a blocked agent as needing you, in purple, never amber', () => {
		const w = unrecorded();
		w.peers = w.peers.map((p) =>
			p.repo === 'collector'
				? { ...p, state: 'blocked', needs: 'Which bucket do I read?' }
				: p
		);
		const chip = agentChip(panel('collector', w).container);
		expect([chip.textContent, chip.getAttribute('data-tone')]).toEqual(['Needs you', 'needs']);
	});
	it("gives the agent its own state while the repo's recorded step needs you", () => {
		const { container } = panel('infra');
		const chip = agentChip(container);
		expect([chip.textContent, chip.getAttribute('data-tone')]).toEqual(['Idle', 'idle']);
		expect(container.querySelector('[aria-label="Needs you"]')).not.toBeNull();
		cleanup();
		const map = render(WorkMap, { props: { work: WORK, joined: true } });
		const node = map.container.querySelector('a[data-repo="infra"] [data-tone]')!;
		expect([node.textContent, node.getAttribute('data-tone')]).toEqual(['Needs you', 'needs']);
	});
	it('reads an agent that asks something as needing you in the agent section', () => {
		const w = {
			...WORK,
			peers: WORK.peers.map((p) =>
				p.repo === 'exporter' ? { ...p, needs: 'Which bucket do I read?' } : p
			)
		};
		const chip = agentChip(panel('exporter', w).container);
		expect([chip.textContent, chip.getAttribute('data-tone')]).toEqual(['Needs you', 'needs']);
	});
	it('says what the agent is doing and for how long, after its state', () => {
		const { container } = panel('exporter');
		const section = container.querySelector('[aria-labelledby="repo-agent-heading"]')!;
		expect(section.querySelector('[data-agent-doing]')?.textContent).toBe('reading row files');
		expect(section.querySelector('[data-agent-since]')?.textContent).toBe('· 50 min');
		const chip = section.querySelector('[data-tone]')!;
		expect(
			chip.compareDocumentPosition(section.querySelector('[data-agent-doing]')!) &
				Node.DOCUMENT_POSITION_FOLLOWING
		).toBeTruthy();
	});
	it('says nothing about doing or since when the agent did not say', () => {
		const section = panel('collector').container.querySelector(
			'[aria-labelledby="repo-agent-heading"]'
		)!;
		expect(section.querySelector('[data-agent-doing]')).toBeNull();
		expect(section.querySelector('[data-agent-since]')).toBeNull();
	});
	it('keeps a ticket key on one line, with its title and status on the same line', () => {
		const { container } = panel('infra');
		const link = container.querySelector('a[data-ticket]')!;
		const key = link.querySelector('[data-ticket-key]')!;
		expect(key.textContent).toBe('ENG-104');
		expect(key.classList).toContain('whitespace-nowrap');
		const row = link.closest('[data-ticket-row]')!;
		expect(row.querySelector('[data-tone]')?.textContent).toBe('In Review');
		expect(row.textContent).toMatch(/Infra: export bucket and job role/);
		expect(row.textContent).not.toMatch(/sam\/eng-104-bucket/);
	});
	it('offers a link from an item to its ticket, inside the part that keeps the window still', () => {
		const { container } = panel('infra');
		const open = container.querySelector('a[data-need-open]')!;
		expect(open.textContent?.trim()).toBe('Open ENG-104');
		expect(open.closest('[data-sveltekit-noscroll]')).not.toBeNull();
	});
});

describe('TaskDigest', () => {
	const [t1, t2] = WORK.tasks;
	afterEach(() => vi.unstubAllGlobals());
	const texts = (request = '[TASK] Read row files', reply = 'DONE: ok') =>
		vi.fn().mockResolvedValue({ ok: true, json: async () => ({ request, reply }) });
	it('digests a recorded task and keeps the raw text closed', () => {
		const { container } = render(TaskDigest, {
			props: { task: t1, workKey: 'ENG-100', now: NOW }
		});
		expect([...container.querySelectorAll('dt')].map((d) => d.textContent)).toEqual([
			'Why',
			'Asked for',
			'Outcome',
			'Evidence',
			'Not verified',
			'Dev evidence',
			'Left for you to decide',
			'Grounding'
		]);
		expect(container.querySelector('a[data-task-session]')?.getAttribute('href')).toBe(
			'/s/22222222-2222-3333-4444-555555555555'
		);
		expect(container.textContent).toMatch(/pytest -q -> 58 passed/);
		expect(container.textContent).toMatch(/answered in 40 min/);
		expect(container.querySelector('details')?.hasAttribute('open')).toBe(false);
	});
	it('fetches the raw text only when it is opened', async () => {
		const fetchMock = texts();
		vi.stubGlobal('fetch', fetchMock);
		const { container, findByText } = render(TaskDigest, {
			props: { task: t1, workKey: 'ENG-100', now: NOW }
		});
		expect(fetchMock).not.toHaveBeenCalled();
		await fireEvent.click(container.querySelector('summary')!);
		expect(await findByText(/\[TASK\] Read row files/)).toBeTruthy();
		expect(fetchMock.mock.calls[0][0]).toMatch(/\/works\/ENG-100\/tasks\/t1$/);
	});
	it('says when the raw text could not be loaded', async () => {
		vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('down')));
		const { container, findByText } = render(TaskDigest, {
			props: { task: t1, workKey: 'ENG-100', now: NOW }
		});
		await fireEvent.click(container.querySelector('summary')!);
		expect(await findByText('Could not load the text')).toBeTruthy();
	});
	it('shows what was handed back, and says when the text was cut', async () => {
		vi.stubGlobal('fetch', texts('r', 'p'));
		const task = { ...t1, ready_for_you: 'Apply the change in dev.', cut: true };
		const { container, findByText } = render(TaskDigest, {
			props: { task, workKey: 'ENG-100', now: NOW }
		});
		expect([...container.querySelectorAll('dt')].map((d) => d.textContent)).toContain(
			'Handed back to you'
		);
		await fireEvent.click(container.querySelector('summary')!);
		expect(await findByText(/cut at 8,000 characters/)).toBeTruthy();
	});
	it('shows only what a task has', () => {
		const { container, getByText } = render(TaskDigest, {
			props: { task: t2, workKey: 'ENG-100', now: NOW }
		});
		expect(getByText('Add the export bucket')).toBeTruthy();
		expect(container.textContent).toMatch(/No reply yet/);
		expect(container.querySelectorAll('dt')).toHaveLength(0);
	});
	it('asks once, however often the text is opened and closed', async () => {
		const fetchMock = texts();
		vi.stubGlobal('fetch', fetchMock);
		const { container, findByText } = render(TaskDigest, {
			props: { task: t1, workKey: 'ENG-100', now: NOW }
		});
		const summary = container.querySelector('summary')!;
		await fireEvent.click(summary);
		await findByText(/\[TASK\] Read row files/);
		await fireEvent.click(summary);
		await fireEvent.click(summary);
		expect(container.querySelector('details')?.hasAttribute('open')).toBe(true);
		expect(fetchMock).toHaveBeenCalledTimes(1);
	});
	it('shows the request and reply as plain text, with line breaks kept', async () => {
		vi.stubGlobal('fetch', texts('Ask <b>now</b>\nthen wait', 'DONE'));
		const { container, findByText } = render(TaskDigest, {
			props: { task: t1, workKey: 'ENG-100', now: NOW }
		});
		await fireEvent.click(container.querySelector('summary')!);
		const request = await findByText(/Ask <b>now<\/b>/);
		expect(container.querySelector('details b')).toBeNull();
		expect(request.classList).toContain('whitespace-pre-wrap');
	});
	it('keeps the line breaks of its free-text fields and folds each by CSS to four lines', () => {
		const task = { ...t1, ready_for_you: 'Apply in dev.\nThen tell Sam.' };
		const { container } = render(TaskDigest, {
			props: { task, workKey: 'ENG-100', now: NOW }
		});
		const dd = (label: string) =>
			[...container.querySelectorAll('dt')].find((d) => d.textContent === label)!
				.nextElementSibling!;
		const fields: [string, string][] = [
			['Why', t1.goal],
			['Asked for', t1.need],
			['Outcome', t1.outcome],
			['Not verified', t1.not_verified],
			['Handed back to you', task.ready_for_you],
			['Dev evidence', t1.extra[0].text]
		];
		for (const [label, text] of fields) {
			const block = dd(label).querySelector('[data-clamp-text]')!;
			expect(block.textContent).toBe(text);
			expect(block.classList).toContain('whitespace-pre-line');
			expect(block.getAttribute('style')).toContain('--lines: 4');
			expect(block.className).not.toMatch(/truncate/);
		}
		const evidence = [...dd('Evidence').querySelectorAll('[data-clamp-text]')];
		expect(evidence.map((e) => e.textContent)).toEqual([t1.committed, t1.tests, t1.changed]);
		expect(dd('Grounding').querySelector('[data-clamp-text]')).toBeNull();
		expect(dd('Left for you to decide').querySelector('[data-clamp-text]')).toBeNull();
	});
	it('offers the whole of a long field, and keeps it in the page while folded', async () => {
		const goal = 'A large account runs out of memory. '.repeat(12).trim();
		const { container, getByRole } = render(TaskDigest, {
			props: { task: { ...t1, goal }, workKey: 'ENG-100', now: NOW }
		});
		const block = container.querySelector('dd [data-clamp-text]')!;
		expect(block.textContent).toBe(goal);
		expect(block.classList).toContain('clamp');
		const more = getByRole('button', { name: 'Show all' });
		expect(more.getAttribute('aria-expanded')).toBe('false');
		await fireEvent.click(more);
		expect(more.textContent?.trim()).toBe('Show less');
		expect(block.classList).not.toContain('clamp');
	});
	it('links the session only when karma has indexed it', () => {
		const { container } = render(TaskDigest, {
			props: { task: t2, workKey: 'ENG-100', now: NOW }
		});
		expect(container.querySelector('a[data-task-session]')).toBeNull();
	});
	it('does not carry one task raw text over to another', async () => {
		vi.stubGlobal('fetch', texts());
		const { container, findByText, queryByText, rerender } = render(TaskDigest, {
			props: { task: t1, workKey: 'ENG-100', now: NOW }
		});
		await fireEvent.click(container.querySelector('summary')!);
		await findByText(/\[TASK\] Read row files/);
		vi.stubGlobal('fetch', texts('[TASK] Add the bucket', 'DONE: added'));
		await rerender({ task: t2, workKey: 'ENG-100', now: NOW });
		expect(await findByText(/\[TASK\] Add the bucket/)).toBeTruthy();
		expect(queryByText(/Read row files/)).toBeNull();
	});
	it('asks again when the task gets its reply while the text is open', async () => {
		const first = texts('[TASK] Add the bucket', '');
		vi.stubGlobal('fetch', first);
		const { container, findByText, rerender } = render(TaskDigest, {
			props: { task: t2, workKey: 'ENG-100', now: NOW }
		});
		await fireEvent.click(container.querySelector('summary')!);
		await findByText('Not recorded');
		expect(first).toHaveBeenCalledTimes(1);
		const second = texts('[TASK] Add the bucket', 'DONE: bucket added');
		vi.stubGlobal('fetch', second);
		await rerender({
			task: { ...t2, answered_at: '2026-12-01T12:10:00Z' },
			workKey: 'ENG-100',
			now: NOW
		});
		expect(await findByText('DONE: bucket added')).toBeTruthy();
		expect(second).toHaveBeenCalledTimes(1);
	});
	it('does not ask again for a task that has not changed', async () => {
		const fetchMock = texts();
		vi.stubGlobal('fetch', fetchMock);
		const { container, findByText, rerender } = render(TaskDigest, {
			props: { task: t1, workKey: 'ENG-100', now: NOW }
		});
		await fireEvent.click(container.querySelector('summary')!);
		await findByText(/\[TASK\] Read row files/);
		await rerender({ task: { ...t1 }, workKey: 'ENG-100', now: NOW + 30_000 });
		expect(await findByText(/\[TASK\] Read row files/)).toBeTruthy();
		expect(fetchMock).toHaveBeenCalledTimes(1);
	});
	it('says the text could not be loaded when the answer is an error status', async () => {
		vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 404 }));
		const { container, findByText } = render(TaskDigest, {
			props: { task: t1, workKey: 'ENG-100', now: NOW }
		});
		await fireEvent.click(container.querySelector('summary')!);
		expect(await findByText('Could not load the text')).toBeTruthy();
	});
	it('asks again when it is reopened after a failure', async () => {
		const fetchMock = vi
			.fn()
			.mockResolvedValueOnce({ ok: false, status: 500 })
			.mockResolvedValue({
				ok: true,
				json: async () => ({ request: '[TASK] Read row files', reply: 'DONE: ok' })
			});
		vi.stubGlobal('fetch', fetchMock);
		const { container, findByText, queryByText } = render(TaskDigest, {
			props: { task: t1, workKey: 'ENG-100', now: NOW }
		});
		const summary = container.querySelector('summary')!;
		await fireEvent.click(summary);
		await findByText('Could not load the text');
		await fireEvent.click(summary);
		await waitFor(() => expect(queryByText('Could not load the text')).toBeNull());
		await fireEvent.click(summary);
		expect(await findByText(/\[TASK\] Read row files/)).toBeTruthy();
		expect(fetchMock).toHaveBeenCalledTimes(2);
	});
	it('does not ask again when it is reopened after the text was loaded', async () => {
		const fetchMock = texts();
		vi.stubGlobal('fetch', fetchMock);
		const { container, findByText, queryByText } = render(TaskDigest, {
			props: { task: t1, workKey: 'ENG-100', now: NOW }
		});
		const summary = container.querySelector('summary')!;
		await fireEvent.click(summary);
		await findByText(/\[TASK\] Read row files/);
		await fireEvent.click(summary);
		await waitFor(() => expect(queryByText(/\[TASK\] Read row files/)).toBeNull());
		await fireEvent.click(summary);
		expect(await findByText(/\[TASK\] Read row files/)).toBeTruthy();
		expect(fetchMock).toHaveBeenCalledTimes(1);
	});
});

describe('TicketPanel', () => {
	const panel = (ticket: string, work = WORK, repo = 'infra', joined = true) =>
		render(TicketPanel, { props: { work, repo, ticket, joined, now: NOW } });
	it('shows the ticket, what it needs from you, its tasks and the way deeper', () => {
		const { getByText, container } = panel('ENG-104');
		expect(getByText('Infra: export bucket and job role')).toBeTruthy();
		expect(getByText('local-agent work approve ENG-100 s4')).toBeTruthy();
		expect(getByText('Add the export bucket')).toBeTruthy();
		expect(container.querySelector('a[data-session]')?.getAttribute('href')).toBe(
			'/s/44444444-2222-3333-4444-555555555555'
		);
		expect(container.querySelector('a[data-tracker]')?.getAttribute('href')).toBe(
			'https://linear.app/x/issue/ENG-104'
		);
	});
	it('says when no task was recorded for the ticket', () =>
		expect(panel('ENG-105').getByText('No task recorded for this ticket yet')).toBeTruthy());
	it('unknown ticket', () =>
		expect(panel('ENG-999').getByText('infra has no ticket ENG-999 in ENG-100')).toBeTruthy());
	it('leads with the ticket title in the first heading, which can take focus', () => {
		for (const ticket of ['ENG-104', 'ENG-999']) {
			const first = panel(ticket).container.querySelector('h1, h2')!;
			expect(first.tagName).toBe('H2');
			expect(first.getAttribute('tabindex')).toBe('-1');
		}
		const known = panel('ENG-104').container.querySelector('h2')!;
		expect(known.textContent?.trim()).toBe('Infra: export bucket and job role');
	});
	it('opens the tracker in a new tab and keeps the window moving to the top', () => {
		const tracker = panel('ENG-104').container.querySelector('a[data-tracker]')!;
		expect(tracker.getAttribute('target')).toBe('_blank');
		expect(tracker.getAttribute('rel')).toBe('noopener noreferrer');
		expect(tracker.hasAttribute('data-sveltekit-noscroll')).toBe(false);
	});
	it("links to karma's ticket page when karma knows the ticket", () => {
		const tickets = WORK.tickets.map((t) =>
			t.key === 'ENG-104'
				? { ...t, karma_ticket: { provider: 'linear', external_key: 'ENG-104' } }
				: t
		);
		const { container } = panel('ENG-104', { ...WORK, tickets });
		const link = container.querySelector('a[data-karma-ticket]')!;
		expect(link.getAttribute('href')).toBe('/tickets/linear/ENG-104');
		expect(link.hasAttribute('data-sveltekit-noscroll')).toBe(false);
		expect(container.querySelector('a[data-tracker]')).toBeNull();
	});
	it('names the ticket without a link when the Work has no tracker address', () => {
		const { container, getByText } = panel('ENG-104', { ...WORK, url: '' });
		expect(container.querySelector('a[data-tracker], a[data-karma-ticket]')).toBeNull();
		expect(getByText('ENG-104')).toBeTruthy();
	});
	it('shows the status, PR and branch of the ticket', () => {
		const { container } = panel('ENG-104');
		expect(container.textContent).toMatch(/In Review/);
		expect(container.textContent).toMatch(/sam\/eng-104-bucket/);
		expect(container.textContent).toMatch(/PR #230 open/);
	});
	it('links the agent session only when karma has indexed it, and keeps scrolling to the top', () => {
		const session = panel('ENG-102', WORK, 'exporter').container.querySelector(
			'a[data-session]'
		)!;
		expect(session.hasAttribute('data-sveltekit-noscroll')).toBe(false);
		const none = panel('ENG-101', WORK, 'collector').container;
		expect(none.querySelector('a[data-session]')).toBeNull();
		expect(none.textContent).toMatch(/eng-100-collector/);
	});
	it('lists the tasks of the ticket, latest first', () => {
		const tasks = [
			{ ...WORK.tasks[1], id: 'old', title: 'Older ask', asked_at: '2026-12-01T08:00:00Z' },
			{ ...WORK.tasks[1], id: 'new', title: 'Newer ask', asked_at: '2026-12-01T12:00:00Z' },
			{ ...WORK.tasks[1], id: 'none', title: 'Undated ask', asked_at: '' }
		];
		const { container } = panel('ENG-104', { ...WORK, tasks });
		const titles = [...container.querySelectorAll('[data-task] h3')].map((h) => h.textContent);
		expect(titles).toEqual(['Newer ask', 'Older ask', 'Undated ask']);
	});
	it("shows the ticket's own decisions", () => {
		const { container } = panel('ENG-102', WORK, 'exporter');
		expect(
			[...container.querySelectorAll('[data-decision]')].map((li) =>
				li.getAttribute('data-decision')
			)
		).toEqual(['d4']);
	});
	it('says the next steps are unknown only when the Work is open and has steps', () => {
		const said = /local-agent did not say which steps are next/;
		expect(panel('ENG-104', { ...WORK, next_known: false }).container.textContent).toMatch(
			said
		);
		expect(panel('ENG-104').container.textContent).not.toMatch(said);
		const closed = { ...WORK, next_known: false, closed: '2026-12-05' };
		expect(panel('ENG-104', closed).container.textContent).not.toMatch(said);
	});
	it('shows the PR text under the way deeper', () => {
		const { container } = panel('ENG-104');
		const deeper = container.querySelector('[aria-labelledby="ticket-deeper-heading"]')!;
		expect(deeper.textContent).toMatch(/PR #230 open/);
		expect(deeper.textContent).toMatch(/Every tool call and message behind this ticket/);
	});
});

describe('RepoPanel, tasks with no ticket', () => {
	it('gives a task that names no ticket a place', () => {
		const tasks = [
			...WORK.tasks,
			{
				...WORK.tasks[1],
				id: 't3',
				ticket: '',
				title: 'Check the bucket policy',
				asked_at: '2026-12-01T10:00:00Z'
			}
		];
		const { container } = render(RepoPanel, {
			props: { work: { ...WORK, tasks }, repo: 'infra', joined: true, now: NOW }
		});
		expect(container.textContent).toMatch(/Tasks with no ticket/);
		expect(container.textContent).toMatch(/Check the bucket policy/);
	});
	it('shows a latest task that names no ticket once, and then has no such section', () => {
		const tasks = [
			...WORK.tasks,
			{
				...WORK.tasks[1],
				id: 't3',
				ticket: '',
				title: 'Check the bucket policy',
				asked_at: '2026-12-01T12:30:00Z'
			}
		];
		const { container } = render(RepoPanel, {
			props: { work: { ...WORK, tasks }, repo: 'infra', joined: true, now: NOW }
		});
		const titles = [...container.querySelectorAll('[data-task] h3')].map((h) => h.textContent);
		expect(titles).toEqual(['Check the bucket policy']);
		expect(container.querySelector('[aria-labelledby="repo-latest-heading"]')).not.toBeNull();
		expect(container.textContent).not.toMatch(/Tasks with no ticket/);
	});
	it('lists the other tasks that name no ticket, latest first, under the latest one', () => {
		const loose = (id: string, asked_at: string) => ({
			...WORK.tasks[1],
			id,
			ticket: '',
			title: `Ask ${id}`,
			asked_at
		});
		const tasks = [
			...WORK.tasks,
			loose('a', '2026-12-01T08:00:00Z'),
			loose('c', '2026-12-01T12:30:00Z'),
			loose('b', '2026-12-01T09:00:00Z')
		];
		const { container } = render(RepoPanel, {
			props: { work: { ...WORK, tasks }, repo: 'infra', joined: true, now: NOW }
		});
		const section = container.querySelector('[aria-labelledby="repo-loose-heading"]')!;
		expect([...section.querySelectorAll('[data-task] h3')].map((h) => h.textContent)).toEqual([
			'Ask b',
			'Ask a'
		]);
	});
	it('has no such section when every task has a ticket', () => {
		const { container } = render(RepoPanel, {
			props: { work: WORK, repo: 'infra', joined: true, now: NOW }
		});
		expect(container.textContent).not.toMatch(/Tasks with no ticket/);
	});
});

describe('RepoPanel, a repo with only stage 1 data', () => {
	const bare = () => ({ ...unrecorded(), tasks: WORK.tasks });
	it('leads with the latest task and names what is not recorded in one line', () => {
		const { container, getByText } = render(RepoPanel, {
			props: { work: bare(), repo: 'exporter', joined: true, now: NOW }
		});
		expect(getByText('Latest task')).toBeTruthy();
		expect(container.textContent).toMatch(/pytest -q -> 58 passed/);
		expect(getByText('Not recorded yet: next steps, hand-offs, decisions')).toBeTruthy();
		expect(container.textContent).not.toMatch(/None recorded yet/);
		expect(container.textContent).not.toMatch(/Next steps/);
	});
	it('names only what is missing', () => {
		const { container, getByText } = render(RepoPanel, {
			props: { work: WORK, repo: 'infra', joined: true, now: NOW }
		});
		// the fixture records no decision for infra, so that is the one that is missing
		expect(getByText('Not recorded yet: decisions')).toBeTruthy();
		expect(container.textContent).not.toMatch(/Not recorded yet: .*(next steps|hand-offs)/);
	});
	it('names nothing when every part is recorded', () => {
		const decisions = [...WORK.decisions, { ...WORK.decisions[3], id: 'x1', repo: 'infra' }];
		const { container } = render(RepoPanel, {
			props: { work: { ...WORK, decisions }, repo: 'infra', joined: true, now: NOW }
		});
		expect(container.textContent).not.toMatch(/Not recorded yet/);
	});
	it('has no latest task when the repo has none', () => {
		const { container } = render(RepoPanel, {
			props: { work: unrecorded(), repo: 'exporter', joined: true, now: NOW }
		});
		expect(container.textContent).not.toMatch(/Latest task/);
	});
	it('keeps "No steps waiting" when steps were recorded and all are settled', () => {
		const steps = WORK.steps.filter((s) => s.id === 's1');
		const { container } = render(RepoPanel, {
			props: { work: { ...WORK, steps }, repo: 'infra', joined: true, now: NOW }
		});
		expect(container.textContent).toMatch(/No steps waiting/);
		expect(container.textContent).not.toMatch(/Not recorded yet: next steps/);
	});
	it('shows the latest task of the repo, not an earlier one', () => {
		const tasks = [
			{ ...WORK.tasks[1], id: 'new', title: 'Newest ask', asked_at: '2026-12-01T12:30:00Z' },
			{ ...WORK.tasks[1], id: 'old', title: 'Oldest ask', asked_at: '2026-12-01T08:00:00Z' }
		];
		const { container } = render(RepoPanel, {
			props: { work: { ...WORK, tasks }, repo: 'infra', joined: true, now: NOW }
		});
		const latest = container.querySelector('[aria-labelledby="repo-latest-heading"]')!;
		expect(latest.textContent).toMatch(/Newest ask/);
		expect(latest.textContent).not.toMatch(/Oldest ask/);
	});
});

describe('panels, and keeping the window still', () => {
	const keeps = (el: Element | null | undefined) => !!el?.closest('[data-sveltekit-noscroll]');
	it('RepoPanel keeps the window still for the links in Needs you, not for the session link', () => {
		const { container } = render(RepoPanel, {
			props: { work: WORK, repo: 'infra', joined: true, now: NOW }
		});
		expect(keeps(container.querySelector('[aria-label="Needs you"]'))).toBe(true);
		expect(keeps(container.querySelector('a[data-session]'))).toBe(false);
	});
	it('TicketPanel keeps the window still for the links in Needs you, not for the session and tracker links', () => {
		const { container } = render(TicketPanel, {
			props: { work: WORK, repo: 'infra', ticket: 'ENG-104', joined: true, now: NOW }
		});
		expect(keeps(container.querySelector('[aria-label="Needs you"]'))).toBe(true);
		expect(keeps(container.querySelector('a[data-session]'))).toBe(false);
		expect(keeps(container.querySelector('a[data-tracker]'))).toBe(false);
	});
	it('TicketPanel does not keep the window still for the link to the session that answered', () => {
		const { container } = render(TicketPanel, {
			props: { work: WORK, repo: 'exporter', ticket: 'ENG-102', joined: true, now: NOW }
		});
		expect(keeps(container.querySelector('a[data-task-session]'))).toBe(false);
	});
});

describe('ClampText', () => {
	const block = (container: HTMLElement) => container.querySelector('[data-clamp-text]')!;
	it('shows short text whole, with its line breaks and no button', () => {
		const { container, queryByRole } = render(ClampText, {
			props: { text: 'Apply in dev.\nThen tell Sam.' }
		});
		expect(block(container).textContent).toBe('Apply in dev.\nThen tell Sam.');
		expect(block(container).classList).toContain('whitespace-pre-line');
		expect(block(container).classList).not.toContain('clamp');
		expect(queryByRole('button')).toBeNull();
	});
	it('folds text with more lines than it shows, and unfolds it on a tall plain button', async () => {
		const text = ['one', 'two', 'three', 'four', 'five'].join('\n');
		const { container, getByRole } = render(ClampText, { props: { text } });
		expect(block(container).getAttribute('style')).toContain('--lines: 4');
		expect(block(container).classList).toContain('clamp');
		const button = getByRole('button', { name: 'Show all' });
		expect(button.getAttribute('aria-expanded')).toBe('false');
		expect(button.classList).toContain('min-h-11');
		await fireEvent.click(button);
		expect(button.getAttribute('aria-expanded')).toBe('true');
		expect(button.textContent?.trim()).toBe('Show less');
		expect(block(container).textContent).toBe(text);
		await fireEvent.click(button);
		expect(block(container).classList).toContain('clamp');
	});
	it('folds text longer than its lines times 80 characters, and takes its lines from a prop', () => {
		const folds = (length: number, lines?: number) => {
			const { queryByRole } = render(ClampText, {
				props: { text: 'x'.repeat(length), lines }
			});
			const found = queryByRole('button', { name: 'Show all' }) !== null;
			cleanup();
			return found;
		};
		expect([folds(320), folds(321), folds(480, 6), folds(481, 6)]).toEqual([
			false,
			true,
			false,
			true
		]);
	});
	it('does nothing on Esc, which the page uses to go up a layer', async () => {
		const { getByRole } = render(ClampText, { props: { text: 'x'.repeat(400) } });
		const button = getByRole('button', { name: 'Show all' });
		const seen = vi.fn((e: KeyboardEvent) => e.defaultPrevented);
		window.addEventListener('keydown', seen);
		await fireEvent.keyDown(button, { key: 'Escape' });
		window.removeEventListener('keydown', seen);
		expect(seen).toHaveReturnedWith(false);
		expect(button.getAttribute('aria-expanded')).toBe('false');
	});
});
