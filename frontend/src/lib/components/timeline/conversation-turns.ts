/** Groups a session's timeline into turns (prompt → work → answer) for the Conversation view. */

import type { LiveSessionStatus, TimelineEvent } from '$lib/api-types';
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

/** Every opener starts a turn; events before the first one form a turn of their own. */
export function groupTurns(events: TimelineEvent[], commands = true): ConversationTurn[] {
	const turns: ConversationTurn[] = [];
	let prompt: TimelineEvent | null = null;
	let body: TimelineEvent[] = [];
	for (const event of events) {
		if (opensTurn(event, commands)) {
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
		return pending.filter((e) => !['AskUserQuestion', 'ExitPlanMode'].includes(tool(e)));
	}
	return [];
}

/**
 * Which turn to show after the timeline changed. A reader on an older turn is never moved.
 * A reader on the newest follows to a newer one only when there was nothing to take away:
 * that turn has no answer and its steps are not open.
 */
export function nextShownTurn(
	turns: ConversationTurn[],
	shownId: string | null,
	previousNewestId: string | null,
	stepsOpen: boolean
): string | null {
	const newest = turns[turns.length - 1];
	if (!newest) return shownId;
	const shown = turns.find((t) => t.id === shownId);
	if (!shown) return newest.id;
	const wasNewest = shown.id === previousNewestId && newest.id !== previousNewestId;
	return wasNewest && !shown.answer && !stepsOpen ? newest.id : shown.id;
}

/** The id the newest turn has, without grouping the whole timeline. */
export function newestTurnId(events: TimelineEvent[], commands = true): string | null {
	for (let i = events.length - 1; i >= 0; i--) {
		if (opensTurn(events[i], commands)) return events[i].id;
	}
	return events[0] ? `before-${events[0].id}` : null;
}

/** The one line shown while the session does not wait on the reader. */
export function quietLine(
	status: LiveSessionStatus | null,
	stopReason: string | null,
	endTime: string | null | undefined
): string {
	if (status === 'starting' || status === 'active') {
		return 'Claude is working. Nothing waits on you.';
	}
	if (status === 'interrupted') return stopReason ?? 'Claude stopped on an error.';
	// No live record: the session may be waiting unseen, so say only what is known
	if (!status) return endTime ? `Last activity ${formatDate(endTime)}.` : '';
	if (status === 'ended' && endTime) {
		return `Finished ${formatDate(endTime)}. Nothing waits on you.`;
	}
	return 'Nothing waits on you.';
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

/**
 * The session's state in words, for the header. Without a live record it gives only the last
 * activity: the session may be waiting unseen.
 */
export function stateWords(status: LiveSessionStatus | null, endTime: string | null | undefined) {
	const WORDS: Partial<Record<LiveSessionStatus, string>> = {
		starting: 'Starting',
		active: 'Working',
		idle: 'Idle',
		waiting: 'Waiting on you',
		stopped: 'Stopped',
		stale: 'Stale',
		interrupted: 'Stopped on an error'
	};
	if (status && WORDS[status]) return WORDS[status];
	if (!endTime) return status === 'ended' ? 'Finished' : '';
	// The date only when it is not today
	const when = formatClock(endTime, new Date().toISOString());
	return status === 'ended' ? `Finished ${when}` : `Last activity ${when}`;
}

/** One prompt as the strip, its list and the narrow page's picker name it. */
export interface PromptRow {
	id: string;
	text: string;
	clock: string;
	/** "Mon, Dec 28": the list's headings */
	day: string;
	files: number;
	failed: number;
	waiting: boolean;
}

export function promptRows(
	turns: ConversationTurn[],
	waitingId: string | null,
	start: string
): PromptRow[] {
	return turns.map((turn) => {
		const work = turnWork(turn);
		const at = turn.prompt?.timestamp ?? start;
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
			waiting: turn.id === waitingId
		};
	});
}

/** Where a reader is who is not at the default place: a turn, and how far into it. */
export interface Place {
	id: string;
	offset: number;
}
