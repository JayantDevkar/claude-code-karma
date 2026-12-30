import type { TimelineEvent, TimelineEventType } from '$lib/api-types';

let n = 0;
export function ev(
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
export const prompt = (text: string) => ev('prompt', { full_content: text }, text);
export const reply = (text: string) => ev('response', { full_text: text }, text);
export const tool = (name: string, metadata: Record<string, unknown> = {}, summary?: string) =>
	ev('tool_call', { tool_name: name, tool_id: `t${n}`, has_result: true, ...metadata }, summary);
