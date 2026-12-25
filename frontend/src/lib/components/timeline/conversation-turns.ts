/** Groups a session's timeline into turns (prompt → work → answer) for the Conversation view. */

import type { TimelineEvent } from '$lib/api-types';
import { isFailedTask } from './timeline-display';

export interface ConversationTurn {
	id: string;
	/** The prompt that opens the turn; null for what happened before the first prompt */
	prompt: TimelineEvent | null;
	/** Claude's last answer in the turn */
	answer: TimelineEvent | null;
	/** Everything between the prompt and the answer, in order, intermediate answers included */
	steps: TimelineEvent[];
	/** Work after the last answer, when a turn ended mid-work */
	trailing: TimelineEvent[];
	/** Shown outside the folded steps: unhealed API errors and compactions */
	notices: TimelineEvent[];
}

export interface StepSummary {
	steps: number;
	tools: { name: string; count: number }[];
	subagents: number;
	errors: number;
	filesChanged: number;
	replies: number;
}

const FILE_CHANGING_TOOLS = new Set(['Edit', 'Write', 'MultiEdit', 'NotebookEdit']);

export function isTurnNotice(event: TimelineEvent): boolean {
	if (event.event_type === 'compaction') return true;
	return event.event_type === 'api_error' && !event.metadata?.healed;
}

function buildTurn(prompt: TimelineEvent | null, body: TimelineEvent[]): ConversationTurn {
	let answerAt = -1;
	for (let i = body.length - 1; i >= 0; i--) {
		if (body[i].event_type === 'response') {
			answerAt = i;
			break;
		}
	}
	const before = answerAt >= 0 ? body.slice(0, answerAt) : body;
	const after = answerAt >= 0 ? body.slice(answerAt + 1) : [];
	return {
		id: prompt?.id ?? `before-${body[0]?.id ?? 'start'}`,
		prompt,
		answer: answerAt >= 0 ? body[answerAt] : null,
		steps: before.filter((e) => !isTurnNotice(e)),
		trailing: after.filter((e) => !isTurnNotice(e)),
		notices: body.filter(isTurnNotice)
	};
}

/** Every prompt opens a turn; events before the first prompt form a turn of their own. */
export function groupTurns(events: TimelineEvent[]): ConversationTurn[] {
	const turns: ConversationTurn[] = [];
	let prompt: TimelineEvent | null = null;
	let body: TimelineEvent[] = [];
	for (const event of events) {
		if (event.event_type === 'prompt') {
			if (prompt || body.length) turns.push(buildTurn(prompt, body));
			prompt = event;
			body = [];
		} else {
			body.push(event);
		}
	}
	if (prompt || body.length) turns.push(buildTurn(prompt, body));
	return turns;
}

/** "list_pull_requests" for "mcp__github__list_pull_requests"; built-in names as they are. */
export function shortToolName(name: string): string {
	if (!name.startsWith('mcp__')) return name;
	const parts = name.split('__');
	return parts[parts.length - 1] || name;
}

export function summarizeSteps(steps: TimelineEvent[]): StepSummary {
	const tools = new Map<string, number>();
	const files = new Set<string>();
	let subagents = 0;
	let errors = 0;
	let replies = 0;
	for (const event of steps) {
		const meta = event.metadata ?? {};
		switch (event.event_type) {
			case 'tool_call': {
				const name = shortToolName(String(meta.tool_name ?? 'Tool'));
				tools.set(name, (tools.get(name) ?? 0) + 1);
				if (meta.result_status === 'error') errors++;
				if (
					FILE_CHANGING_TOOLS.has(String(meta.tool_name)) &&
					typeof meta.path === 'string'
				) {
					files.add(meta.path);
				}
				break;
			}
			case 'subagent_spawn':
				subagents++;
				break;
			case 'response':
				replies++;
				break;
			case 'task_notification':
				if (isFailedTask(event)) errors++;
				break;
		}
	}
	return {
		steps: steps.length,
		tools: [...tools.entries()]
			.map(([name, count]) => ({ name, count }))
			.sort((a, b) => b.count - a.count || a.name.localeCompare(b.name)),
		subagents,
		errors,
		filesChanged: files.size,
		replies
	};
}

/** Time since the session started: "+50s", "+3m 07s", "+2h 05m", "+1d 4h". */
export function formatOffset(timestamp: string, start: string): string {
	const total = Math.max(0, Math.floor((Date.parse(timestamp) - Date.parse(start)) / 1000));
	const d = Math.floor(total / 86400);
	const h = Math.floor((total % 86400) / 3600);
	const m = Math.floor((total % 3600) / 60);
	const s = total % 60;
	if (d > 0) return `+${d}d ${h}h`;
	if (h > 0) return `+${h}h ${String(m).padStart(2, '0')}m`;
	if (m > 0) return `+${m}m ${String(s).padStart(2, '0')}s`;
	return `+${s}s`;
}

/** "2m 10s", "45s", "1h 20m": how long a span of work took. */
export function formatSpan(seconds: number): string {
	const total = Math.max(0, Math.round(seconds));
	const h = Math.floor(total / 3600);
	const m = Math.floor((total % 3600) / 60);
	const s = total % 60;
	if (h > 0) return `${h}h ${m}m`;
	if (m > 0) return s ? `${m}m ${s}s` : `${m}m`;
	return `${s}s`;
}
