import { describe, it, expect, afterEach, vi } from 'vitest';
import { render, cleanup, fireEvent } from '@testing-library/svelte';
import CopyLine from '$lib/components/works/CopyLine.svelte';
import NeedsYou from '$lib/components/works/NeedsYou.svelte';
import WorkRow from '$lib/components/works/WorkRow.svelte';
import ZoomBar from '$lib/components/works/ZoomBar.svelte';
import { allNeeds } from '$lib/utils/works-view';
import { unrecorded, WORK } from './fixtures/works-command-center';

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
