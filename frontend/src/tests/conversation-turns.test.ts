import { describe, it, expect } from 'vitest';
import type { TimelineEvent, TimelineEventType } from '$lib/api-types';
import {
	groupTurns,
	summarizeSteps,
	shortToolName,
	formatOffset,
	formatSpan,
	turnWork,
	waitingCalls,
	nextShownTurn,
	newestTurnId,
	quietLine,
	promptLine,
	opensTurn,
	commandLine,
	repliesFrom
} from '$lib/components/timeline/conversation-turns';

let n = 0;
function ev(type: TimelineEventType, metadata: Record<string, unknown> = {}): TimelineEvent {
	n++;
	return {
		id: `e${n}`,
		timestamp: new Date(Date.UTC(2026, 10, 23, 19, 0, n)).toISOString(),
		event_type: type,
		title: type,
		actor: 'session',
		actor_type: type === 'prompt' ? 'user' : 'session',
		metadata
	};
}

describe('groupTurns', () => {
	it('opens a turn at each prompt and takes the last response as the answer', () => {
		const p1 = ev('prompt');
		const think = ev('thinking');
		const early = ev('response');
		const bash = ev('tool_call', { tool_name: 'Bash' });
		const final = ev('response');
		const p2 = ev('prompt');
		const turns = groupTurns([p1, think, early, bash, final, p2]);
		expect(turns).toHaveLength(2);
		expect(turns[0].prompt).toBe(p1);
		expect(turns[0].answer).toBe(final);
		expect(turns[0].steps).toEqual([think, early, bash]);
		expect(turns[1].prompt).toBe(p2);
		expect(turns[1].answer).toBeNull();
	});

	it('keeps events before the first prompt as a turn without a prompt', () => {
		const notice = ev('system_notice');
		const p = ev('prompt');
		const turns = groupTurns([notice, p]);
		expect(turns[0].prompt).toBeNull();
		expect(turns[0].steps).toEqual([notice]);
	});

	it('lifts unhealed API errors and compactions out of the folded steps', () => {
		const p = ev('prompt');
		const healed = ev('api_error', { healed: true });
		const failed = ev('api_error', { kind: 'limit' });
		const compact = ev('compaction');
		const after = ev('tool_call', { tool_name: 'Read' });
		const [turn] = groupTurns([p, healed, failed, compact, after]);
		expect(turn.notices).toEqual([failed, compact]);
		expect(turn.steps).toEqual([healed, after]);
	});

	it('keeps work after the last answer apart from the work before it', () => {
		const p = ev('prompt');
		const answer = ev('response');
		const late = ev('tool_call', { tool_name: 'Bash' });
		const [turn] = groupTurns([p, answer, late]);
		expect(turn.answer).toBe(answer);
		expect(turn.steps).toEqual([]);
		expect(turn.trailing).toEqual([late]);
	});
});

describe('summarizeSteps', () => {
	it('counts tools, files changed, subagents, errors and replies', () => {
		const s = summarizeSteps([
			ev('tool_call', { tool_name: 'Bash' }),
			ev('tool_call', { tool_name: 'Bash', result_status: 'error' }),
			ev('tool_call', { tool_name: 'Edit', path: '/a.ts' }),
			ev('tool_call', { tool_name: 'Edit', path: '/a.ts' }),
			ev('tool_call', { tool_name: 'Write', path: '/b.ts' }),
			ev('tool_call', { tool_name: 'mcp__github__list_pull_requests' }),
			ev('subagent_spawn'),
			ev('response'),
			ev('task_notification', { task_status: 'failed' })
		]);
		expect(s.tools.slice(0, 2)).toEqual([
			{ name: 'Bash', count: 2 },
			{ name: 'Edit', count: 2 }
		]);
		expect(s.tools.map((t) => t.name)).toContain('list_pull_requests');
		expect(s.filesChanged).toBe(2);
		expect(s.subagents).toBe(1);
		expect(s.errors).toBe(2);
		expect(s.replies).toBe(1);
		expect(s.steps).toBe(9);
	});
});

describe('formatting', () => {
	it('shortens MCP tool names only', () => {
		expect(shortToolName('mcp__plugin_slack_slack__slack_read_thread')).toBe(
			'slack_read_thread'
		);
		expect(shortToolName('Bash')).toBe('Bash');
	});

	it('writes offsets with units', () => {
		const start = '2026-11-23T19:00:00Z';
		expect(formatOffset('2026-11-23T19:00:50Z', start)).toBe('+50s');
		expect(formatOffset('2026-11-23T19:03:07Z', start)).toBe('+3m 07s');
		expect(formatOffset('2026-11-23T21:05:00Z', start)).toBe('+2h 05m');
		expect(formatOffset('2026-11-25T23:00:00Z', start)).toBe('+2d 4h');
	});

	it('writes spans of work', () => {
		expect(formatSpan(45)).toBe('45s');
		expect(formatSpan(130)).toBe('2m 10s');
		expect(formatSpan(4800)).toBe('1h 20m');
	});
});

describe('turnWork', () => {
	it('lists edited files and failed shell commands, leaving failed edits out', () => {
		const p = ev('prompt');
		const [turn] = groupTurns([
			p,
			ev('tool_call', { tool_name: 'Edit', path: '/a.ts' }),
			ev('tool_call', { tool_name: 'Edit', path: '/a.ts' }),
			ev('tool_call', { tool_name: 'Edit', path: '/c.ts', result_status: 'error' }),
			ev('tool_call', { tool_name: 'NotebookEdit', notebook_path: '/n.ipynb' }),
			ev('tool_call', { tool_name: 'Bash', result_status: 'error' }),
			ev('subagent_spawn'),
			ev('response'),
			ev('tool_call', { tool_name: 'Write', path: '/b.ts' })
		]);
		const work = turnWork(turn);
		expect(work.files.map((f) => [f.path, f.count])).toEqual([
			['/a.ts', 2],
			['/n.ipynb', 1],
			['/b.ts', 1]
		]);
		expect(work.failedCommands).toHaveLength(1);
		expect(work.otherErrors).toBe(1);
		expect(work.subagents).toHaveLength(1);
		expect(work.all).toHaveLength(7);
	});
});

describe('waitingCalls', () => {
	const p = ev('prompt');
	const done = ev('tool_call', { tool_name: 'Read', tool_id: 't0', has_result: true });
	const ask = ev('tool_call', { tool_name: 'AskUserQuestion', tool_id: 't1' });
	const bash = ev('tool_call', { tool_name: 'Bash', tool_id: 't2' });
	const [turn] = groupTurns([p, done, ask, bash]);

	it('picks the pending calls that match what the session waits for', () => {
		expect(waitingCalls(turn, 'question')).toEqual([ask]);
		expect(waitingCalls(turn, 'plan')).toEqual([]);
		expect(waitingCalls(turn, 'permission')).toEqual([bash]);
		expect(waitingCalls(turn, 'unknown')).toEqual([]);
		expect(waitingCalls(undefined, 'question')).toEqual([]);
	});

	it('counts a pending call of any event type', () => {
		const calls = [
			ev('skill_invocation', { tool_name: 'Skill', tool_id: 's' }),
			ev('subagent_spawn', { tool_name: 'Agent', tool_id: 'a' }),
			ev('message', { tool_name: 'SendMessage', tool_id: 'm' })
		];
		const [t] = groupTurns([ev('prompt'), ...calls]);
		expect(waitingCalls(t, 'permission')).toEqual(calls);
	});
});

describe('nextShownTurn', () => {
	const p1 = ev('prompt');
	const a1 = ev('response');
	const p2 = ev('prompt');
	const p3 = ev('prompt');
	const answered = groupTurns([p1, a1, p2]);
	const later = groupTurns([p1, a1, p2, p3]);

	it('starts on the newest turn, and returns there when the shown one is gone', () => {
		expect(nextShownTurn(answered, null, null, false)).toBe(p2.id);
		expect(nextShownTurn(answered, 'gone', p2.id, false)).toBe(p2.id);
		expect(nextShownTurn([], 'kept', null, false)).toBe('kept');
	});

	it('never moves a reader on an older turn', () => {
		expect(nextShownTurn(later, p1.id, p2.id, false)).toBe(p1.id);
	});

	it('follows from the newest turn only when there was nothing to take away', () => {
		expect(nextShownTurn(later, p2.id, p2.id, false)).toBe(p3.id);
		expect(nextShownTurn(later, p2.id, p2.id, true)).toBe(p2.id);
		const read = groupTurns([p1, a1, p2]);
		expect(nextShownTurn(read, p1.id, p1.id, false)).toBe(p1.id);
	});
});

describe('the lines around a turn', () => {
	it('names the newest turn as groupTurns does', () => {
		const notice = ev('system_notice');
		const p = ev('prompt');
		expect(newestTurnId([notice])).toBe(groupTurns([notice])[0].id);
		expect(newestTurnId([notice, p])).toBe(p.id);
		expect(newestTurnId([])).toBeNull();
	});

	it('says in one line that nothing waits', () => {
		expect(quietLine('active', null, null)).toBe('Claude is working. Nothing waits on you.');
		expect(quietLine('idle', null, '2026-12-29T09:00:00Z')).toBe('Nothing waits on you.');
		expect(quietLine('interrupted', 'Stopped by usage limit', null)).toBe(
			'Stopped by usage limit'
		);
		expect(quietLine('ended', null, '2026-12-29T09:00:00Z')).toMatch(/^Finished Dec 29, /);
		expect(quietLine(null, null, '2026-12-29T09:00:00Z')).toMatch(
			/^Last activity Dec 29, [^.]+\.$/
		);
		expect(quietLine(null, null, null)).toBe('');
	});

	it('has a line for a turn with no text of its own', () => {
		expect(promptLine(groupTurns([ev('system_notice')])[0])).toBe('Before the first prompt');
		const image = ev('prompt', { image_attachments: [{}] });
		expect(promptLine(groupTurns([image])[0])).toBe('(image)');
	});
});

describe('typed commands', () => {
	const typed = (type: TimelineEventType, name: string, args: string) => ({
		...ev(type, {
			command_name: name,
			full_content: `<command-message>${name}</command-message><command-args>${args}</command-args>`,
			skill_body: 'SKILL BODY'
		}),
		actor_type: 'user' as const
	});
	const prove = typed('skill_invocation', 'prove', 'the export bug');
	const scope = typed('command_invocation', '/scope', '');
	const builtin = typed('builtin_command', 'model', 'opus');
	const byClaude = ev('skill_invocation', { command_name: 'prove', tool_id: 't' });

	it('opens a turn for a command or skill you typed, and no other', () => {
		const events = [prove, byClaude, builtin, scope];
		expect(events.map((e) => opensTurn(e))).toEqual([true, false, false, true]);
		expect(groupTurns(events).map((t) => t.id)).toEqual([prove.id, scope.id]);
		expect(newestTurnId([prove, builtin])).toBe(prove.id);
	});

	it('leaves a subagent page to its prompts', () => {
		const p = ev('prompt');
		expect(groupTurns([p, prove], false)).toHaveLength(1);
		expect(newestTurnId([p, prove], false)).toBe(p.id);
	});

	it('words the command as typed', () => {
		expect(commandLine(prove)).toBe('/prove the export bug');
		expect(commandLine(scope)).toBe('/scope');
		expect(commandLine(ev('prompt'))).toBeNull();
		expect(promptLine(groupTurns([prove])[0])).toBe('/prove the export bug');
	});
});

describe('repliesFrom', () => {
	it('keeps the reply on screen and adds the later ones', () => {
		const [p, a, b] = [ev('prompt'), ev('response'), ev('response')];
		const [turn] = groupTurns([p, a, b]);
		expect(repliesFrom(turn, a.id)).toEqual([a, b]);
		expect(repliesFrom(turn, null)).toEqual([b]);
	});
});
