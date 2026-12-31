/** Groups a session's timeline into turns (prompt → work → answer) for the Conversation view. */

import type { TimelineEvent } from '$lib/api-types';
import { formatDate } from '$lib/utils';
import { isFailedTask } from './timeline-display';

export interface ConversationTurn {
	id: string;
	/** The prompt or typed command that opens the turn; null for what came before the first */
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

export function isTurnNotice(event: TimelineEvent, shown?: ReadonlySet<string>): boolean {
	if (event.event_type === 'compaction' || shown?.has(event.id)) return true;
	return event.event_type === 'api_error' && !event.metadata?.healed;
}

/** You pressed Esc while Claude worked. */
export function isInterruption(event: TimelineEvent): boolean {
	return event.event_type === 'system_notice' && event.metadata?.kind === 'interrupted';
}

function buildTurn(
	prompt: TimelineEvent | null,
	body: TimelineEvent[],
	shown?: ReadonlySet<string>
): ConversationTurn {
	const notice = (e: TimelineEvent) => isTurnNotice(e, shown);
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
		steps: before.filter((e) => !notice(e)),
		trailing: after.filter((e) => !notice(e)),
		notices: body.filter(notice)
	};
}

/**
 * A prompt, or a slash command or skill you typed. Built-ins do not count, nor does a skill
 * Claude started. `commands` is false on a subagent's page, where only prompts open turns.
 */
export function opensTurn(event: TimelineEvent, commands = true): boolean {
	if (event.event_type === 'prompt') return true;
	if (!commands || event.actor_type !== 'user') return false;
	return event.event_type === 'command_invocation' || event.event_type === 'skill_invocation';
}

/** "/prove the export bug" for a typed command, never the skill's body; null for a prompt. */
export function commandLine(event: TimelineEvent): string | null {
	if (event.event_type === 'prompt') return null;
	const name = String(event.metadata?.command_name ?? '').replace(/^\//, '');
	if (!name) return event.title;
	const full = String(event.metadata?.full_content ?? '');
	const args = full.match(/<command-args>([\s\S]*?)<\/command-args>/)?.[1].trim();
	return args ? `/${name} ${args}` : `/${name}`;
}

/**
 * Every opener starts a turn; events before the first one form a turn of their own.
 * `shown` names notices already on screen, which stay notices though since healed.
 */
export function groupTurns(
	events: TimelineEvent[],
	commands = true,
	shown?: ReadonlySet<string>
): ConversationTurn[] {
	const turns: ConversationTurn[] = [];
	let prompt: TimelineEvent | null = null;
	let body: TimelineEvent[] = [];
	for (const event of events) {
		if (opensTurn(event, commands)) {
			if (prompt || body.length) turns.push(buildTurn(prompt, body, shown));
			prompt = event;
			body = [];
		} else {
			body.push(event);
		}
	}
	if (prompt || body.length) turns.push(buildTurn(prompt, body, shown));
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

const SHELL_TOOLS = new Set(['Bash', 'Shell', 'PowerShell']);

export interface ChangedFile {
	path: string;
	label: string;
	count: number;
}

export interface TurnWork {
	/** Every step of the turn, the ones after the answer included */
	all: TimelineEvent[];
	files: ChangedFile[];
	failedCommands: TimelineEvent[];
	/** Failures that are not a shell command: other tools and background tasks */
	otherErrors: number;
	subagents: TimelineEvent[];
}

/** What a turn did. An edit that failed changed nothing, so it does not count as one. */
export function turnWork(turn: ConversationTurn): TurnWork {
	const all = [...turn.steps, ...turn.trailing];
	const files = new Map<string, ChangedFile>();
	const failedCommands: TimelineEvent[] = [];
	const subagents: TimelineEvent[] = [];
	for (const event of all) {
		if (event.event_type === 'subagent_spawn') subagents.push(event);
		if (event.event_type !== 'tool_call') continue;
		const meta = event.metadata ?? {};
		const name = String(meta.tool_name);
		const failed = meta.result_status === 'error';
		if (failed && SHELL_TOOLS.has(name)) failedCommands.push(event);
		if (failed || !FILE_CHANGING_TOOLS.has(name)) continue;
		// MultiEdit and NotebookEdit keep the tool's own input names
		const input = meta as Record<string, unknown>;
		const path = input.path ?? input.file_path ?? input.notebook_path;
		if (typeof path !== 'string' || !path) continue;
		const file = files.get(path) ?? { path, label: event.summary || path, count: 0 };
		file.count++;
		files.set(path, file);
	}
	return {
		all,
		files: [...files.values()],
		failedCommands,
		otherErrors: summarizeSteps(all).errors - failedCommands.length,
		subagents
	};
}

/**
 * The turn's last tool call failed, or an API error cut it off. A failure Claude went on from
 * does not count, nor does a call you stopped yourself.
 */
export function endedOnError(turn: ConversationTurn): boolean {
	const all = [...turn.steps, ...turn.trailing];
	if (all.some(isInterruption)) return false;
	if (turn.notices.some((e) => e.event_type === 'api_error' && !e.metadata?.healed)) return true;
	const last = all.findLast((e) => e.metadata?.tool_id);
	return last?.metadata?.result_status === 'error';
}

export type WaitingFor = 'question' | 'plan' | 'permission' | 'unknown';

/**
 * The calls of the newest turn that the session may be waiting on. Empty when the timeline
 * does not have them: a subagent asked, or the next poll has not arrived.
 */
export function waitingCalls(
	turn: ConversationTurn | undefined,
	waitingFor: WaitingFor
): TimelineEvent[] {
	if (!turn) return [];
	const pending = [...turn.steps, ...turn.trailing].filter(
		(e) => e.metadata?.tool_id && !e.metadata.has_result
	);
	const tool = (e: TimelineEvent) => String(e.metadata?.tool_name);
	if (waitingFor === 'question') {
		return pending.filter((e) => tool(e) === 'AskUserQuestion').slice(-1);
	}
	if (waitingFor === 'plan') {
		return pending.filter((e) => tool(e) === 'ExitPlanMode').slice(-1);
	}
	if (waitingFor === 'permission') {
		// A launch stays unfinished while its subagent runs, and it is the subagent that asks
		return pending.filter(
			(e) =>
				e.event_type !== 'subagent_spawn' &&
				!['AskUserQuestion', 'ExitPlanMode'].includes(tool(e))
		);
	}
	return [];
}

/** The id the newest turn has, without grouping the whole timeline. */
export function newestTurnId(events: TimelineEvent[], commands = true): string | null {
	for (let i = events.length - 1; i >= 0; i--) {
		if (opensTurn(events[i], commands)) return events[i].id;
	}
	return events[0] ? `before-${events[0].id}` : null;
}

/** "2:02 PM", with the date in front when it is not the day the session started. */
export function formatClock(timestamp: string, start: string): string {
	const date = new Date(timestamp);
	if (date.toDateString() !== new Date(start).toDateString()) return formatDate(timestamp);
	return date.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', hour12: true });
}

/** The line that stands for a turn in the list of prompts. */
export function promptLine(turn: ConversationTurn): string {
	const prompt = turn.prompt;
	if (!prompt) return 'Before the first prompt';
	const command = commandLine(prompt);
	if (command !== null) return command;
	if (prompt.summary) return prompt.summary;
	return prompt.metadata?.image_attachments?.length ? '(image)' : '(empty prompt)';
}

/**
 * The replies to draw: the one first put on screen and every later one, so a running turn adds
 * below instead of replacing. Without one on screen yet, the latest alone.
 */
export function repliesFrom(turn: ConversationTurn, fromId: string | null): TimelineEvent[] {
	const all = turn.steps.filter((e) => e.event_type === 'response');
	if (turn.answer) all.push(turn.answer);
	const at = all.findIndex((e) => e.id === fromId);
	return at >= 0 ? all.slice(at) : all.slice(-1);
}

/** One prompt as the strip, its list and the narrow page's picker name it. */
export interface PromptRow {
	id: string;
	text: string;
	clock: string;
	/** "Mon, Dec 28": the list's headings */
	day: string;
	files: number;
	/** Commands that failed, also those Claude went on from */
	failed: number;
	endedOnError: boolean;
	waiting: boolean;
	/** Claude is still on this turn */
	running: boolean;
}

export function promptRows(
	turns: ConversationTurn[],
	waitingId: string | null,
	start: string,
	runningId: string | null = null
): PromptRow[] {
	return turns.map((turn) => {
		const work = turnWork(turn);
		const at = turn.prompt?.timestamp ?? start;
		const over = turn.id !== waitingId && turn.id !== runningId;
		return {
			id: turn.id,
			text: promptLine(turn),
			clock: formatClock(at, start),
			day: new Date(at).toLocaleDateString('en-US', {
				weekday: 'short',
				month: 'short',
				day: 'numeric'
			}),
			files: work.files.length,
			failed: work.failedCommands.length,
			endedOnError: over && endedOnError(turn),
			waiting: turn.id === waitingId,
			running: turn.id === runningId
		};
	});
}

/** Where a reader is who is not at the default place: a turn, and how far into it. */
export interface Place {
	id: string;
	offset: number;
	/** The first reply that was on screen in this turn: the offset counts it and those after */
	from?: string;
}
