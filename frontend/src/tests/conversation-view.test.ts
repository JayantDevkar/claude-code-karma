import { describe, it, expect, afterEach, beforeAll, vi } from 'vitest';
import { render, cleanup, fireEvent, waitFor } from '@testing-library/svelte';
import type { TimelineEvent, TimelineEventType } from '$lib/api-types';
import ConversationTurns from '$lib/components/timeline/ConversationTurns.svelte';

beforeAll(() => {
	globalThis.CSS ??= { escape: (s: string) => s } as unknown as typeof CSS;
});
afterEach(() => {
	cleanup();
	vi.restoreAllMocks();
});

let n = 0;
function ev(
	type: TimelineEventType,
	metadata: Record<string, unknown> = {},
	summary?: string
): TimelineEvent {
	n++;
	return {
		id: `e${n}`,
		timestamp: new Date(Date.UTC(2026, 11, 29, 9, 0, n)).toISOString(),
		event_type: type,
		title: type,
		summary,
		actor: 'session',
		actor_type: type === 'prompt' ? 'user' : 'session',
		metadata
	};
}
const prompt = (text: string) => ev('prompt', { full_content: text }, text);
const reply = (text: string) => ev('response', { full_text: text }, text);
const tool = (name: string, metadata: Record<string, unknown>, summary?: string) =>
	ev('tool_call', { tool_name: name, tool_id: `t${n}`, has_result: true, ...metadata }, summary);

const first = [
	prompt('Why was the seat sold twice?'),
	tool('Edit', { path: '/x/src/hold.ts' }, 'src/hold.ts'),
	tool('Edit', { path: '/x/src/hold.ts' }, 'src/hold.ts'),
	tool('Bash', { result_status: 'error', command: 'npm test' }, 'npm test'),
	reply('The hold ran out while the first passenger paid.')
];
const second = [prompt('Now fix it'), reply('Fixed, the hold stays alive.')];

const rows = (c: HTMLElement) => Array.from(c.querySelectorAll<HTMLElement>('[data-row]'));
const shown = (c: HTMLElement) =>
	(c.querySelector('article')!.textContent ?? '').replace(/\s+/g, ' ');

describe('one turn at a time', () => {
	it('lists every prompt and shows only the newest turn', () => {
		const { container } = render(ConversationTurns, {
			props: { events: [...first, ...second] }
		});
		expect(rows(container)).toHaveLength(2);
		expect(rows(container)[0].textContent).toContain('1 file');
		expect(rows(container)[0].textContent).toContain('1 failed');
		expect(rows(container)[1].getAttribute('aria-current')).toBe('true');
		expect(shown(container)).toContain('Fixed, the hold stays alive.');
		expect(shown(container)).not.toContain('The hold ran out');
	});

	it('shows the picked turn with its files and failed command', async () => {
		const { container } = render(ConversationTurns, {
			props: { events: [...first, ...second] }
		});
		await fireEvent.click(rows(container)[0]);
		expect(shown(container)).toContain('Changed 1 file');
		expect(shown(container)).toContain('src/hold.ts ×2');
		expect(shown(container)).toContain('1 command failed');
		expect(shown(container)).toContain('All 3 steps');
	});

	it('moves with the arrow keys', async () => {
		const { container } = render(ConversationTurns, {
			props: { events: [...first, ...second] }
		});
		await fireEvent.keyDown(rows(container)[1], { key: 'ArrowUp' });
		expect(rows(container)[0].getAttribute('aria-current')).toBe('true');
		expect(rows(container)[0].tabIndex).toBe(0);
		expect(rows(container)[1].tabIndex).toBe(-1);
	});

	it('keeps an answered turn on screen when a new prompt arrives', async () => {
		const view = render(ConversationTurns, { props: { events: first } });
		await view.rerender({ events: [...first, ...second] });
		expect(shown(view.container)).toContain('The hold ran out');
		expect(rows(view.container)).toHaveLength(2);
	});

	it('follows a new prompt from a turn with nothing to read', async () => {
		const open = [prompt('Start')];
		const view = render(ConversationTurns, { props: { events: open } });
		await view.rerender({ events: [...open, ...second] });
		expect(shown(view.container)).toContain('Fixed, the hold stays alive.');
	});

	it('shows the pending question and its choices', () => {
		const ask = tool('AskUserQuestion', {
			has_result: undefined,
			questions: [
				{
					question: 'Who keeps 14C?',
					options: [{ label: 'First payer' }, { label: 'Neither' }]
				}
			]
		});
		const view = render(ConversationTurns, {
			props: {
				events: [prompt('Draft the email'), ask],
				waitingFor: 'question',
				terminalSessionId: 'abc'
			}
		});
		expect(shown(view.container)).toContain('Who keeps 14C?');
		expect(shown(view.container)).toContain('First payer');
		expect(shown(view.container)).toContain('Claude stopped to ask you something first.');
		expect(view.getByRole('button', { name: /Answer in terminal/ })).toBeTruthy();
		expect(rows(view.container)[0].textContent).toContain('Waiting on you');
	});

	it('names the pending command for a permission, without a button it cannot run', () => {
		const call = tool('Bash', { has_result: undefined, command: 'git push' }, 'git push');
		const view = render(ConversationTurns, {
			props: { events: [prompt('Push it'), call], waitingFor: 'permission' }
		});
		expect(shown(view.container)).toContain('waiting for your permission');
		expect(shown(view.container)).toContain('git push');
		expect(view.queryByRole('button', { name: /Answer in terminal/ })).toBeNull();
		expect(shown(view.container)).toContain('terminal that runs this session');
	});

	it('opens the turn that holds a compaction', async () => {
		const compact = ev('compaction', { trigger: 'auto' });
		const view = render(ConversationTurns, {
			props: { events: [...first, compact, ...second], focusAt: compact.timestamp }
		});
		await waitFor(() => expect(shown(view.container)).toContain('The hold ran out'));
		expect(view.container.querySelector(`[data-at="${compact.timestamp}"]`)).toBeTruthy();
	});
});

const said = (c: HTMLElement) => c.querySelector('[data-announce]')!.textContent;
const NONE = 'No answer to show. Karma leaves out replies of 50 characters or fewer.';

describe('after the review', () => {
	it('shows a typed command once, with its body behind the dialog', () => {
		const command = {
			...ev('skill_invocation', {
				command_name: 'prove',
				full_content:
					'<command-message>prove</command-message><command-args>the export bug</command-args>',
				skill_body: 'LONG SKILL BODY'
			}),
			actor_type: 'user' as const
		};
		const view = render(ConversationTurns, { props: { events: [...first, command] } });
		expect(rows(view.container)).toHaveLength(2);
		expect(shown(view.container).split('/prove the export bug')).toHaveLength(2);
		expect(shown(view.container)).not.toContain('LONG SKILL BODY');
		expect(view.getByRole('button', { name: 'Show the skill instructions' })).toBeTruthy();
	});

	it('says why a finished turn has no answer, and names a reply that work followed', async () => {
		const view = render(ConversationTurns, { props: { events: [prompt('Hi')] } });
		expect(shown(view.container)).toContain(NONE);
		await view.rerender({ events: [...first, tool('Bash', {}, 'ls')] });
		expect(shown(view.container)).toContain("Claude's last long reply");
		expect(shown(view.container)).not.toContain('Claude answered');
	});

	it('adds later replies below while running and keeps them when the turn ends', async () => {
		const p = prompt('Do two things');
		const one = reply('I will look at the files first.');
		const work = tool('Read', {}, 'a.ts');
		const two = reply('Both are done now.');
		const view = render(ConversationTurns, { props: { events: [p, one], running: true } });
		await view.rerender({ events: [p, one, work, two], running: true });
		expect(shown(view.container)).toContain('I will look at the files first.');
		expect(shown(view.container)).toContain('Both are done now.');
		await view.rerender({ events: [p, one, work, two], running: false });
		expect(shown(view.container)).toContain('I will look at the files first.');
		expect(shown(view.container)).toContain('Both are done now.');
	});

	it('names a pending skill call that waits for permission', () => {
		const call = ev(
			'skill_invocation',
			{ tool_name: 'Skill', tool_id: 's' },
			'Invoked /deploy'
		);
		const view = render(ConversationTurns, {
			props: { events: [prompt('Ship'), call], waitingFor: 'permission', running: true }
		});
		expect(view.container.querySelector('.waiting-card')!.textContent).toContain(
			'Invoked /deploy'
		);
	});

	it('follows to a turn that arrived while the view was away', () => {
		const open = prompt('Start');
		const view = render(ConversationTurns, {
			props: { events: [open, ...second], shownId: open.id, previousNewestId: open.id }
		});
		expect(shown(view.container)).toContain('Fixed, the hold stays alive.');
	});

	it('caps the list to the space below it', async () => {
		vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({
			top: 400,
			bottom: 700
		} as DOMRect);
		vi.spyOn(window, 'innerHeight', 'get').mockReturnValue(800);
		const view = render(ConversationTurns, { props: { events: [...first, ...second] } });
		await waitFor(() =>
			expect(view.container.querySelector('ol')!.style.maxHeight).toBe('384px')
		);
	});

	it('does not scroll the page when a list entry is picked', async () => {
		const scroll = vi.fn();
		HTMLElement.prototype.scrollIntoView = scroll;
		vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({
			top: -500,
			bottom: 0
		} as DOMRect);
		const view = render(ConversationTurns, { props: { events: [...first, ...second] } });
		await fireEvent.click(rows(view.container)[0]);
		await new Promise((r) => setTimeout(r, 0));
		expect(scroll).not.toHaveBeenCalled();
		delete (HTMLElement.prototype as { scrollIntoView?: unknown }).scrollIntoView;
	});

	it('announces what the reader shows, never a poll', async () => {
		const view = render(ConversationTurns, { props: { events: first } });
		await view.rerender({ events: [...first, ...second] });
		expect(said(view.container)).toBe('');
		await fireEvent.click(rows(view.container)[1]);
		expect(said(view.container)).toBe('Turn 2 of 2: Now fix it');
		view.component.show(first[0].id);
		await waitFor(() => expect(said(view.container)).toContain('Turn 1 of 2'));
	});
});
