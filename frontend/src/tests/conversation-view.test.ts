import { describe, it, expect, afterEach, beforeAll, beforeEach, vi } from 'vitest';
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

const turnsOf = (c: HTMLElement) => Array.from(c.querySelectorAll<HTMLElement>('[data-turn-id]'));
const text = (el: Element) => (el.textContent ?? '').replace(/\s+/g, ' ');
const NONE = 'No closing answer from Claude.';
const view = (props: Record<string, unknown>) =>
	render(ConversationTurns, { props: props as { events: TimelineEvent[] } });
const fresh = (events: TimelineEvent[]) =>
	events.map((e) => ({ ...e, metadata: { ...e.metadata } }));
const wait = (ms = 0) => new Promise((r) => setTimeout(r, ms));
const scroller = () => {
	const scroll = vi.fn();
	window.scrollBy = scroll as unknown as typeof window.scrollBy;
	return scroll;
};
beforeEach(() => void scroller());

describe('the whole conversation', () => {
	it('shows every turn, each with its prompt, its line of work and its answer', () => {
		const { container } = view({ events: [...first, ...second] });
		const [a, b] = turnsOf(container);
		expect(text(a)).toContain('Why was the seat sold twice?');
		expect(text(a)).toContain('1 file changed');
		expect(text(a)).toContain('1 command failed');
		expect(text(a)).toContain('The hold ran out');
		expect(text(b)).toContain('Fixed, the hold stays alive.');
		expect(container.querySelectorAll('[data-mark]')).toHaveLength(2);
	});

	it('keeps the line breaks of an answer, as the terminal shows them', () => {
		const { container } = view({
			events: [prompt('Where are we?'), reply('Found: a\nNext: b')]
		});
		expect(container.querySelector('.answer p')?.innerHTML).toMatch(
			/Found: a<br\/?>\s*Next: b/
		);
	});

	it('says a cut notice once, and keeps a title that says something else', () => {
		const long = 'You have hit your limit, and it resets at 10:20 in the evening.';
		const cut = { ...ev('api_error', { full_text: long }, long), title: long.slice(0, 30) };
		const own = { ...ev('api_error', {}, 'socket closed'), title: 'API error' };
		const { container } = view({ events: [...second, cut, own] });
		expect(text(container).split('You have hit your limit')).toHaveLength(2);
		expect(text(container)).toContain('API error');
		expect(text(container)).toContain('socket closed');
	});

	it('says at the end that Claude is still working, though it already replied', async () => {
		const events = [...first, ...second];
		const v = view({ events, running: true });
		const marks = () => Array.from(v.container.querySelectorAll('[data-mark]'));
		const running = () => marks().map((m) => m.classList.contains('running'));
		expect(text(v.container)).toContain('Claude is working…');
		expect(running()).toEqual([false, true]);
		expect(marks()[1].getAttribute('aria-label')).toContain('still running');
		await v.rerender({ events, running: true, waitingFor: 'unknown' });
		expect(text(v.container)).not.toContain('Claude is working…');
		await v.rerender({ events, running: false, waitingFor: null });
		expect(text(v.container)).not.toContain('Claude is working…');
		expect(running()).toEqual([false, false]);
	});

	it('does not speak of an answer where nothing was asked', () => {
		const { container } = view({ events: [tool('Bash', { command: 'ls' }, 'ls'), ...second] });
		expect(text(turnsOf(container)[0])).toContain('Before the first prompt');
		expect(text(container)).not.toContain(NONE);
	});

	it('opens the steps and file names one click away', async () => {
		const { container, getByRole } = view({ events: first });
		expect(text(container)).not.toContain('src/hold.ts');
		await fireEvent.click(getByRole('button', { name: /1 file changed/ }));
		expect(text(container)).toContain('src/hold.ts ×2');
	});

	it('shows a long prompt cut, and in full on request, through a poll', async () => {
		const events = [prompt('long\n'.repeat(8)), reply('ok, that is noted.')];
		const v = view({ events });
		await fireEvent.click(v.getByRole('button', { name: 'Show all' }));
		await v.rerender({ events: fresh(events) });
		expect(v.getByRole('button', { name: 'Show less' })).toBeTruthy();
		expect(v.container.querySelector('.cut')).toBeNull();
	});

	it('shows the pending question in the turn that waits', () => {
		const ask = tool('AskUserQuestion', {
			has_result: undefined,
			questions: [{ question: 'Who keeps 14C?', options: [{ label: 'First payer' }] }]
		});
		const v = view({
			events: [...first, prompt('Draft the email'), ask],
			waitingFor: 'question',
			terminalSessionId: 'abc'
		});
		const [a, b] = turnsOf(v.container);
		expect(text(b)).toContain('Who keeps 14C?');
		expect(text(b)).toContain('Claude stopped to ask you something first.');
		expect(text(a)).not.toContain('waiting for your answer');
		expect(v.getByRole('button', { name: /Answer in terminal/ })).toBeTruthy();
		expect(v.container.querySelectorAll('[data-mark]')[1].getAttribute('aria-label')).toContain(
			'waiting on you'
		);
	});

	it('names the pending command for a permission, without a button it cannot run', () => {
		const call = tool('Bash', { has_result: undefined, command: 'git push' }, 'git push');
		const v = view({ events: [prompt('Push it'), call], waitingFor: 'permission' });
		expect(text(v.container)).toContain('waiting for your permission');
		expect(text(v.container)).toContain('git push');
		expect(v.queryByRole('button', { name: /Answer in terminal/ })).toBeNull();
	});

	it('puts the way to answer above the pending calls of a permission', () => {
		const call = (command: string) => tool('Bash', { has_result: undefined, command }, command);
		const v = view({
			events: [prompt('Push it'), call('git push'), call('npm test')],
			waitingFor: 'permission',
			terminalSessionId: 'abc'
		});
		const said = text(v.container.querySelector('.waiting-card')!);
		expect(said.indexOf('Answer in terminal')).toBeGreaterThan(-1);
		expect(said.indexOf('Answer in terminal')).toBeLessThan(said.indexOf('git push'));
	});

	it('names no call when a subagent is the one asking for permission', () => {
		const spawn = ev(
			'subagent_spawn',
			{ tool_name: 'Agent', tool_id: 'a', has_result: undefined },
			'Check the tests'
		);
		const v = view({ events: [prompt('Check it'), spawn], waitingFor: 'permission' });
		const said = text(v.container.querySelector('.waiting-card')!);
		expect(said).toContain('What it asks is shown in the terminal.');
		expect(said).not.toContain('Check the tests');
	});

	it('says that you interrupted, not that an answer is missing', async () => {
		const esc = () => ev('system_notice', { kind: 'interrupted' });
		const v = view({ events: [prompt('Hi'), esc()] });
		expect(text(v.container)).toContain('You interrupted Claude.');
		expect(text(v.container)).not.toContain(NONE);
		await v.rerender({ events: [...first, tool('Bash', {}, 'ls'), esc()] });
		expect(text(v.container)).toContain('You interrupted Claude.');
		expect(text(v.container)).not.toContain('Claude worked on after this reply, with no');
	});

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
		const v = view({ events: [...first, command] });
		expect(turnsOf(v.container)).toHaveLength(2);
		expect(text(turnsOf(v.container)[1])).toContain('/prove the export bug');
		expect(text(v.container)).not.toContain('LONG SKILL BODY');
		expect(v.getByRole('button', { name: 'Show the skill instructions' })).toBeTruthy();
	});

	it('says why a finished turn has no answer, and notes a reply that work followed', async () => {
		const v = view({ events: [prompt('Hi')] });
		expect(text(v.container)).toContain(NONE);
		await v.rerender({ events: [...first, tool('Bash', {}, 'ls')] });
		expect(text(v.container)).toContain('Claude worked on after this reply, with no');
	});

	describe('when background tasks wake Claude between two prompts', () => {
		const done = (words: string) => ({
			...reply(words),
			metadata: { full_text: words, ends_turn: true }
		});
		const report = (name: string) =>
			ev('task_notification', {
				task_status: 'completed',
				task_summary: `Agent "${name}" finished`
			});
		const events = () => [
			prompt('Find other places'),
			tool('Bash', {}, 'ls'),
			reply('Let me look at the rules first.'),
			tool('Bash', {}, 'git log'),
			done('An audit is running.'),
			report('Merge'),
			done('Version 0.81.0 is merged.'),
			report('Audit'),
			done('The audit is back.'),
			report('Blueprint'),
			done('The blueprint is in review.'),
			report('Design review'),
			done('The blueprint passed.')
		];

		it('shows every reply it finished, in order, each under what woke it', () => {
			const { container } = view({ events: [...events(), ...second] });
			const [turn] = turnsOf(container);
			const answers = Array.from(turn.querySelectorAll('.answer .markdown-preview'));
			expect(answers.map((a) => text(a).trim())).toEqual([
				'An audit is running.',
				'Version 0.81.0 is merged.',
				'The audit is back.',
				'The blueprint is in review.',
				'The blueprint passed.'
			]);
			const said = text(turn);
			expect(said.indexOf('Agent "Audit" finished')).toBeLessThan(
				said.indexOf('The audit is back.')
			);
			expect(said).not.toContain('Let me look at the rules first.');
			expect(container.querySelectorAll('[data-mark]')).toHaveLength(2);
		});

		it('moves nothing above when the next one starts and finishes', async () => {
			const all = events();
			const v = view({ events: all.slice(0, 9), running: true });
			const before = Array.from(v.container.querySelectorAll('.part'));
			const words = before.map(text);
			expect(before).toHaveLength(3);
			for (let n = 10; n <= all.length; n++) {
				await v.rerender({ events: fresh(all.slice(0, n)), running: true });
				const now = Array.from(v.container.querySelectorAll('.part')).slice(0, 3);
				expect(now.every((part, i) => part === before[i])).toBe(true);
				expect(now.map(text)).toEqual(words);
			}
			expect(v.container.querySelectorAll('.part')).toHaveLength(5);
		});

		it('says so when it was cut off before it answered the last one', () => {
			const { container } = view({
				events: [...events(), report('Build'), tool('Bash', {}, 'npm test')]
			});
			expect(text(container)).toContain('Claude worked on, with no closing answer.');
		});

		it('leaves out a reply that says nothing, and keeps the line of what woke it', () => {
			const { container } = view({
				events: [...events(), report('Cleanup'), done('No response requested.')]
			});
			const parts = container.querySelectorAll('.part');
			expect(parts).toHaveLength(6);
			expect(text(parts[5])).toContain('Agent "Cleanup" finished');
			expect(parts[5].querySelector('.answer')).toBeNull();
			expect(text(container)).not.toContain('No response requested.');
			expect(text(container)).not.toContain('no closing answer');
		});

		it('names the teammate that woke it, and counts no wait as work', () => {
			const at = (event: TimelineEvent, seconds: number) => ({
				...event,
				timestamp: new Date(Date.UTC(2026, 11, 30, 9, 0, seconds)).toISOString()
			});
			const idle = ev('system_context', { kind: 'agent_idle', agent_name: 'builder' });
			const { container } = view({
				events: [
					at(prompt('Build it'), 0),
					at(tool('Bash', {}, 'ls'), 5),
					at(done('The builder has it.'), 20),
					at({ ...idle, actor_name: 'builder', actor_type: 'subagent' }, 1820),
					at(tool('Bash', {}, 'git log'), 1823),
					at(done('It is built.'), 1830)
				]
			});
			const [one, two] = Array.from(container.querySelectorAll('.part')).map(text);
			expect(one).toContain('20s');
			expect(one).not.toContain('30m');
			expect(two).toContain('builder is idle');
			expect(two).not.toContain('Then');
			expect(two).toContain('10s');
		});

		it('says you interrupted only where you did', () => {
			const stop = ev('system_notice', { kind: 'interrupted' });
			const { container } = view({
				events: [
					prompt('Go on'),
					done('Started.'),
					stop,
					report('Build'),
					tool('Bash', {}, 'npm test')
				]
			});
			expect(text(container)).not.toContain('You interrupted Claude.');
			expect(text(container)).toContain('Claude worked on, with no closing answer.');
		});
	});

	it('adds later replies below while running and keeps them when the turn ends', async () => {
		const p = prompt('Do two things');
		const one = reply('I will look at the files first.');
		const work = tool('Read', {}, 'a.ts');
		const two = reply('Both are done now.');
		const v = view({ events: [p, one], running: true });
		await v.rerender({ events: [p, one, work, two], running: true });
		await v.rerender({ events: [p, one, work, two], running: false });
		expect(text(v.container)).toContain('I will look at the files first.');
		expect(text(v.container)).toContain('Both are done now.');
	});

	it('keeps the same elements, and an open fold, when a poll replaces the events', async () => {
		const v = view({ events: first, running: true });
		await fireEvent.click(v.getByRole('button', { name: /1 file changed/ }));
		const before = turnsOf(v.container)[0];
		const paragraph = before.querySelector('.markdown-preview p');
		await v.rerender({ events: [...fresh(first), ...second], running: true });
		expect(turnsOf(v.container)[0]).toBe(before);
		expect(before.querySelector('.markdown-preview p')).toBe(paragraph);
		expect(before.querySelector('.body.boxed')).toBeTruthy();
	});

	it('keeps the line under a prompt when a turn ends without a step', async () => {
		const events = [prompt('Hello there')];
		const v = view({ events, running: true });
		expect(text(v.container)).toContain('No steps yet');
		await v.rerender({ events: fresh(events), running: false });
		expect(text(v.container)).toContain('No steps');
	});

	it('cuts a very long answer only far past what a reader meets', () => {
		const v = view({ events: [prompt('Report'), reply(`${'word '.repeat(2000)}NEEDLE`)] });
		expect(text(v.container)).toContain('NEEDLE');
		expect(v.queryByRole('button', { name: 'Show all' })).toBeNull();
	});
});

describe('where the reader is', () => {
	// The page is 5000px tall; the two turns start at these tops
	function layout(tops: number[]) {
		vi.spyOn(document.documentElement, 'scrollHeight', 'get').mockReturnValue(5000);
		vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (
			this: HTMLElement
		) {
			const all = Array.from(document.querySelectorAll('[data-turn-id]'));
			const top = tops[all.indexOf(this)] ?? 0;
			return { top, bottom: top + 100, height: 100 } as DOMRect;
		});
	}

	it('opens at the newest turn, or at the place it is given', async () => {
		layout([68, 900]);
		const scroll = scroller();
		view({ events: [...first, ...second] });
		await wait();
		expect(scroll.mock.calls[0][0].top).toBe(832);
		cleanup();
		layout([500, 900]);
		const again = scroller();
		view({ events: [...first, ...second], place: { id: first[0].id, offset: 200 } });
		await wait();
		expect(again.mock.calls[0][0].top).toBe(632);
	});

	it('does not move the page or the reading mark on a poll', async () => {
		layout([68, 900]);
		const events = [...first, ...second];
		const v = view({ events, place: { id: first[0].id, offset: 0 } });
		await wait();
		const scroll = scroller();
		await v.rerender({ events: [...fresh(events), prompt('And the refund?')] });
		await wait(30);
		expect(scroll).not.toHaveBeenCalled();
		expect(v.container.querySelector('[aria-current="true"]')?.id).toBe(`mark-${first[0].id}`);
	});

	it('goes to a picked prompt and says so, never on a poll', async () => {
		layout([68, 900]);
		const events = [...first, ...second];
		const v = view({ events });
		const said = () => v.container.querySelector('[data-announce]')!.textContent;
		await wait();
		await v.rerender({ events: fresh(events) });
		expect(said()).toBe('');
		const scroll = scroller();
		await fireEvent.change(v.getByRole('combobox', { name: 'Prompt' }), {
			target: { value: first[0].id }
		});
		expect(said()).toBe('Turn 1 of 2: Why was the seat sold twice?');
		expect(scroll).not.toHaveBeenCalled();
		await fireEvent.change(v.getByRole('combobox', { name: 'Prompt' }), {
			target: { value: second[0].id }
		});
		expect(scroll.mock.calls[0][0].top).toBe(832);
	});

	it('writes the place once scrolling settles, not per frame', async () => {
		const tops = [68, 900];
		layout(tops);
		const written: unknown[] = [];
		let place: unknown = null;
		view({
			events: [...first, ...second],
			get place() {
				return place;
			},
			set place(value: unknown) {
				place = value;
				written.push(value);
			}
		});
		await wait(300);
		written.length = 0;
		tops.splice(0, 2, -100, 700);
		// The reader takes over from the landing
		await fireEvent.wheel(window);
		for (let i = 0; i < 5; i++) {
			await fireEvent.scroll(window);
			await wait(20);
		}
		expect(written).toHaveLength(0);
		await wait(300);
		expect(written).toEqual([{ id: first[0].id, offset: 168, from: first[4].id }]);
	});

	it('jumps to a compaction', async () => {
		layout([68, 900]);
		const compact = ev('compaction', { trigger: 'auto' });
		const done = vi.fn();
		const v = view({
			events: [...first, compact, ...second],
			focusAt: compact.timestamp,
			onFocused: done
		});
		await waitFor(() => expect(done).toHaveBeenCalled());
		expect(v.container.querySelector(`[data-at="${compact.timestamp}"]`)).toBeTruthy();
	});
});
