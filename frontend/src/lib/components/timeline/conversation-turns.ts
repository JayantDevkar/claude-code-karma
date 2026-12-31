/**
 * Groups a session's timeline for the Conversation view. A prompt opens a turn. Claude can finish
 * several replies in one turn, because a background task or a message can wake it again without a
 * prompt, so a turn is a list of parts: what woke Claude, the work it did, the reply it finished.
 */

import type { TimelineEvent } from '$lib/api-types';
import { formatDate } from '$lib/utils';
import { isFailedTask } from './timeline-display';

export interface TurnPart {
	/** The turn's id for its first part */
	id: string;
	/** What started this part when it was not the prompt; null when Claude just went on */
	wokenBy: TimelineEvent | null;
	/** The reply that closes the part; in the last part, the latest one so far */
	answer: TimelineEvent | null;
	/** Everything before the answer, in order, short remarks between tool calls included */
	steps: TimelineEvent[];
	/** What came after the answer without starting a new part */
	trailing: TimelineEvent[];
	/** Shown outside the folded steps: unhealed API errors and compactions */
	notices: TimelineEvent[];
}

export interface ConversationTurn {
	id: string;
	/** The prompt or typed command that opens the turn; null for what came before the first */
	prompt: TimelineEvent | null;
	/** In order, never empty */
	parts: TurnPart[];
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

/**
 * A reply that closes its part and is always shown in full: Claude stopped there, or it is too
 * long to be a remark between two tool calls.
 */
export function isFinishedReply(event: TimelineEvent): boolean {
	if (event.event_type !== 'response') return false;
	return !!(event.metadata?.ends_turn || event.metadata?.is_big_response);
}

/**
 * What Claude Code or Claude writes when a wake needs no answer. It ends the part like any
 * finished reply, but there is nothing in it to read, so it is not drawn.
 */
export function isEmptyReply(event: TimelineEvent | null): boolean {
	if (event?.event_type !== 'response') return false;
	return String(event.metadata?.full_text ?? '').trim() === 'No response requested.';
}

/** Something other than a prompt that sets Claude to work. */
function wakesClaude(event: TimelineEvent): boolean {
	if (event.event_type === 'message') return event.metadata?.direction !== 'out';
	return ['task_notification', 'scheduled_fire', 'shell_command'].includes(event.event_type);
}

// Can follow a finished reply without Claude doing anything
const PASSIVE = new Set<string>([
	'system_notice',
	'system_context',
	'builtin_command',
	'api_error',
	'compaction'
]);

// A teammate that stops working reports it, and the report sets Claude to work. It stays with the
// part before it, because when it arrives nothing says yet that Claude will go on.
const isIdleReport = (event: TimelineEvent) =>
	event.event_type === 'system_context' && event.metadata?.kind === 'agent_idle';

const newPart = (id: string, wokenBy: TimelineEvent | null = null): TurnPart => ({
	id,
	wokenBy,
	answer: null,
	steps: [],
	trailing: [],
	notices: []
});

/** An event's part depends only on the events before it, so a poll never moves one. */
function splitParts(id: string, body: TimelineEvent[], shown?: ReadonlySet<string>): TurnPart[] {
	let part = newPart(id);
	const parts = [part];
	for (const event of body) {
		if (part.answer && !PASSIVE.has(event.event_type)) {
			const woke = wakesClaude(event) ? event : part.trailing.findLast(isIdleReport);
			part = newPart(`after-${part.answer.id}`, woke);
			parts.push(part);
		}
		if (isTurnNotice(event, shown)) part.notices.push(event);
		else if (isFinishedReply(event)) part.answer = event;
		else (part.answer ? part.trailing : part.steps).push(event);
	}
	if (!part.answer) {
		const at = part.steps.findLastIndex((e) => e.event_type === 'response');
		if (at >= 0) {
			part.answer = part.steps[at];
			part.trailing = part.steps.slice(at + 1);
			part.steps = part.steps.slice(0, at);
		}
	}
	return parts;
}

function buildTurn(
	prompt: TimelineEvent | null,
	body: TimelineEvent[],
	shown?: ReadonlySet<string>
): ConversationTurn {
	const id = prompt?.id ?? `before-${body[0]?.id ?? 'start'}`;
	return { id, prompt, parts: splitParts(id, body, shown) };
}

/** The last thing Claude did in a part. What only arrived after that is a wait, not work. */
export function lastWork(part: TurnPart): TimelineEvent | null {
	const did = (e: TimelineEvent) => !PASSIVE.has(e.event_type) && !wakesClaude(e);
	return part.trailing.findLast(did) ?? part.answer ?? part.steps.findLast(did) ?? null;
}

/** Every step of the parts, the ones after an answer included. */
export function stepsOf(parts: TurnPart[]): TimelineEvent[] {
	return parts.flatMap((part) => [...part.steps, ...part.trailing]);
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
	/** Every step, the ones after an answer included */
	all: TimelineEvent[];
	files: ChangedFile[];
	failedCommands: TimelineEvent[];
	/** Failures that are not a shell command: other tools and background tasks */
	otherErrors: number;
	subagents: TimelineEvent[];
}

/** What was done. An edit that failed changed nothing, so it does not count as one. */
export function turnWork(parts: TurnPart[]): TurnWork {
	const all = stepsOf(parts);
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
	const all = stepsOf(turn.parts);
	if (all.some(isInterruption)) return false;
	const notices = turn.parts.flatMap((part) => part.notices);
	if (notices.some((e) => e.event_type === 'api_error' && !e.metadata?.healed)) return true;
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
	const pending = stepsOf(turn.parts).filter(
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

/** The newest reply of the turn that says something. */
export function latestReply(turn: ConversationTurn): TimelineEvent | null {
	return turn.parts.findLast((p) => p.answer && !isEmptyReply(p.answer))?.answer ?? null;
}

/**
 * The replies to draw, by part: the answer of every part unless it is empty, and each reply from `fromId` on. That
 * one was on screen while the turn ran, so a running turn adds below instead of replacing.
 */
export function shownReplies(turn: ConversationTurn, fromId: string | null): TimelineEvent[][] {
	let from = false;
	return turn.parts.map((part) => {
		const replies = part.steps.filter((e) => e.event_type === 'response');
		if (part.answer) replies.push(part.answer);
		return replies.filter((e) => {
			from ||= e.id === fromId;
			return !isEmptyReply(e) && (from || e === part.answer);
		});
	});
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
		const work = turnWork(turn.parts);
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
