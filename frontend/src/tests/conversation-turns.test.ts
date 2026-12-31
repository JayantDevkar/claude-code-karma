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
	newestTurnId,
	promptLine,
	promptRows,
	opensTurn,
	commandLine,
	lastWork,
	latestReply,
	shownReplies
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
		expect(turns[0].parts).toHaveLength(1);
		expect(turns[0].parts[0].answer).toBe(final);
		expect(turns[0].parts[0].steps).toEqual([think, early, bash]);
		expect(turns[1].prompt).toBe(p2);
		expect(turns[1].parts[0].answer).toBeNull();
	});

	it('keeps events before the first prompt as a turn without a prompt', () => {
		const notice = ev('system_notice');
		const p = ev('prompt');
		const turns = groupTurns([notice, p]);
		expect(turns[0].prompt).toBeNull();
		expect(turns[0].parts[0].steps).toEqual([notice]);
	});

	it('lifts unhealed API errors and compactions out of the folded steps', () => {
		const p = ev('prompt');
		const healed = ev('api_error', { healed: true });
		const failed = ev('api_error', { kind: 'limit' });
		const compact = ev('compaction');
		const after = ev('tool_call', { tool_name: 'Read' });
		const [turn] = groupTurns([p, healed, failed, compact, after]);
		expect(turn.parts[0].notices).toEqual([failed, compact]);
		expect(turn.parts[0].steps).toEqual([healed, after]);
	});

	it('keeps work after the last answer apart from the work before it', () => {
		const p = ev('prompt');
		const answer = ev('response');
		const late = ev('tool_call', { tool_name: 'Bash' });
		const [turn] = groupTurns([p, answer, late]);
		const [part] = turn.parts;
		expect(part.answer).toBe(answer);
		expect(part.steps).toEqual([]);
		expect(part.trailing).toEqual([late]);
	});
});

describe('the parts of a turn', () => {
	const done = () => ev('response', { ends_turn: true });
	const big = () => ev('response', { is_big_response: true });
	const short = () => ev('response');
	const bash = () => ev('tool_call', { tool_name: 'Bash', tool_id: 't' });
	const report = () => ev('task_notification', { task_summary: 'Agent "Audit" finished' });

	it('closes a part at every reply Claude finished, and names what woke it again', () => {
		const [p, spawn, one, audit, look, two] = [
			ev('prompt'),
			ev('subagent_spawn'),
			done(),
			report(),
			bash(),
			done()
		];
		const [turn] = groupTurns([p, spawn, one, audit, look, two]);
		expect(turn.parts.map((part) => part.answer)).toEqual([one, two]);
		expect(turn.parts.map((part) => part.wokenBy)).toEqual([null, audit]);
		expect(turn.parts.map((part) => part.steps)).toEqual([[spawn], [audit, look]]);
		expect(latestReply(turn)).toBe(two);
	});

	it('never folds a long reply, also when Claude went straight on to a tool', () => {
		const [remark, plan, look, end] = [short(), big(), bash(), done()];
		const [turn] = groupTurns([ev('prompt'), remark, bash(), plan, look, end]);
		expect(shownReplies(turn, null)).toEqual([[plan], [end]]);
		expect(turn.parts[1].wokenBy).toBeNull();
	});

	it('is not split by a notice that follows the last reply', () => {
		const [end, recap, compact] = [done(), ev('system_notice'), ev('compaction')];
		const [turn] = groupTurns([ev('prompt'), end, recap, compact]);
		expect(turn.parts).toHaveLength(1);
		expect(turn.parts[0].trailing).toEqual([recap]);
		expect(turn.parts[0].notices).toEqual([compact]);
	});

	it('takes an incoming message as a wake, not one Claude sent', () => {
		const wokenBy = (direction: string) =>
			groupTurns([ev('prompt'), done(), ev('message', { direction }), done()])[0].parts[1]
				.wokenBy;
		expect(wokenBy('in')).not.toBeNull();
		expect(wokenBy('out')).toBeNull();
	});

	it('names the teammate whose idle report woke Claude, and leaves the report in place', () => {
		const idle = () => ev('system_context', { kind: 'agent_idle' });
		const [one, first, second, look] = [done(), idle(), idle(), ev('thinking')];
		const [turn] = groupTurns([ev('prompt'), one, first, second, look, done()]);
		expect(turn.parts[0].trailing).toEqual([first, second]);
		expect(turn.parts[1].wokenBy).toBe(second);
		expect(turn.parts[1].steps).toEqual([look]);
	});

	it('names no waker for other context, and prefers what opens the part', () => {
		const wokenBy = (...events: TimelineEvent[]) =>
			groupTurns([ev('prompt'), done(), ...events, done()])[0].parts[1].wokenBy;
		expect(wokenBy(ev('system_context', { kind: 'system_reminder' }), bash())).toBeNull();
		const audit = report();
		expect(wokenBy(ev('system_context', { kind: 'agent_idle' }), audit)).toBe(audit);
	});

	it('ends a part at the last thing Claude did, not at what arrived later', () => {
		const partOf = (...events: TimelineEvent[]) =>
			groupTurns([ev('prompt'), ...events])[0].parts[0];
		const [end, remark, call] = [done(), short(), bash()];
		expect(lastWork(partOf(bash(), end, ev('system_notice'), ev('system_context')))).toBe(end);
		expect(lastWork(partOf(remark, call, ev('system_notice')))).toBe(call);
		expect(lastWork(partOf(call, ev('system_notice')))).toBe(call);
		expect(lastWork(partOf(ev('system_notice')))).toBeNull();
	});

	it('closes a part at an empty reply, but never draws it', () => {
		const empty = ev('response', { ends_turn: true, full_text: 'No response requested.' });
		const [one, audit] = [done(), report()];
		const [turn] = groupTurns([ev('prompt'), one, audit, empty, report(), bash()]);
		expect(turn.parts).toHaveLength(3);
		expect(shownReplies(turn, one.id)).toEqual([[one], [], []]);
		expect(latestReply(turn)).toBe(one);
	});

	it('never moves an event to another part, or renames a part, as the turn grows', () => {
		const events = [
			ev('prompt'),
			bash(),
			short(),
			bash(),
			big(),
			ev('system_context', { kind: 'agent_idle' }),
			ev('api_error'),
			report(),
			ev('thinking'),
			short(),
			bash(),
			done(),
			ev('system_notice'),
			done(),
			report()
		];
		const where = (upTo: number) => {
			const found = new Map<string, string>();
			for (const part of groupTurns(events.slice(0, upTo))[0].parts) {
				const all = [...part.steps, ...part.trailing, ...part.notices];
				for (const e of part.answer ? [...all, part.answer] : all) found.set(e.id, part.id);
			}
			return found;
		};
		const final = where(events.length);
		expect(final.size).toBe(events.length - 1);
		for (let i = 1; i < events.length; i++) {
			for (const [id, part] of where(i)) expect(final.get(id)).toBe(part);
		}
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
		const work = turnWork(turn.parts);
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

describe('a turn that ended on an error', () => {
	const call = (result_status?: string) =>
		ev('tool_call', { tool_name: 'Bash', tool_id: 't', result_status });
	const rowOf = (events: TimelineEvent[], waiting = false, running = false) => {
		const turns = groupTurns(events);
		const id = turns[0].id;
		return promptRows(turns, waiting ? id : null, '', running ? id : null)[0];
	};
	const answer = ev('response');

	it('is one whose last call failed, also when Claude then answered', () => {
		expect(rowOf([ev('prompt'), call(), call('error')]).endedOnError).toBe(true);
		expect(rowOf([ev('prompt'), call('error'), answer]).endedOnError).toBe(true);
		const wentOn = rowOf([ev('prompt'), call('error'), call(), answer]);
		expect(wentOn.endedOnError).toBe(false);
		expect(wentOn.failed).toBe(1);
	});

	it('is one an API error cut off, not one that recovered', () => {
		expect(rowOf([ev('prompt'), call(), ev('api_error')]).endedOnError).toBe(true);
		const healed = ev('api_error', { healed: true });
		expect(rowOf([ev('prompt'), healed, answer]).endedOnError).toBe(false);
	});

	it('is not one you stopped, or one that is not over', () => {
		const esc = ev('system_notice', { kind: 'interrupted' });
		expect(rowOf([ev('prompt'), call('error'), esc]).endedOnError).toBe(false);
		expect(rowOf([ev('prompt'), call('error')], true).endedOnError).toBe(false);
		expect(rowOf([ev('prompt'), call('error')], false, true).endedOnError).toBe(false);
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

	it('counts a pending call of any event type, but not the launch of a running subagent', () => {
		const calls = [
			ev('skill_invocation', { tool_name: 'Skill', tool_id: 's' }),
			ev('message', { tool_name: 'SendMessage', tool_id: 'm' })
		];
		const spawn = ev('subagent_spawn', { tool_name: 'Agent', tool_id: 'a' });
		const [t] = groupTurns([ev('prompt'), spawn, ...calls]);
		expect(waitingCalls(t, 'permission')).toEqual(calls);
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

describe('shownReplies', () => {
	it('keeps the reply on screen and adds the later ones', () => {
		const [p, a, b] = [ev('prompt'), ev('response'), ev('response')];
		const [turn] = groupTurns([p, a, b]);
		expect(shownReplies(turn, a.id)).toEqual([[a, b]]);
		expect(shownReplies(turn, null)).toEqual([[b]]);
	});
});
