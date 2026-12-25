import { describe, it, expect } from 'vitest';
import type { TimelineEvent, TimelineEventType } from '$lib/api-types';
import {
	groupTurns,
	summarizeSteps,
	shortToolName,
	formatOffset,
	formatSpan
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
