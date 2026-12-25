import type { SubagentState, SubagentSummary } from '$lib/api-types';

export type StatusTone = 'live' | 'warn' | 'error' | 'muted';

export interface AgentStatus {
	label: string;
	tone: StatusTone;
}

/** How the agent ended, or that it is still running; a live hook state wins over the transcript */
export function agentStatus(agent: SubagentSummary, live?: SubagentState): AgentStatus {
	if (live?.status === 'running') return { label: 'running', tone: 'live' };
	if (agent.ended_by === 'limit') return { label: 'usage limit', tone: 'warn' };
	if (agent.ended_by === 'refusal') return { label: 'refused', tone: 'error' };
	if (agent.ended_by === 'api_error' || live?.status === 'error')
		return { label: 'API error', tone: 'error' };
	if (live?.status === 'interrupted') return { label: 'interrupted', tone: 'warn' };
	return agent.result ? { label: 'done', tone: 'muted' } : { label: 'no answer', tone: 'muted' };
}

/** The first line worth reading: no blank lines, code fences, heading marks or bold markers */
export function firstLine(text?: string | null): string {
	const line = (text ?? '').split('\n').find((l) => l.trim() && !/^\s*(```|~~~)/.test(l)) ?? '';
	return line
		.replace(/^\s*#+\s*/, '')
		.replace(/\*\*/g, '')
		.trim();
}

export type AgentSort = 'started' | 'duration' | 'cost';

export interface AgentGroup {
	type: string;
	agents: SubagentSummary[];
	cost: number;
	seconds: number;
}

const OTHER = 'Other';

const byKey: Record<AgentSort, (a: SubagentSummary, b: SubagentSummary) => number> = {
	started: (a, b) => (a.start_time ?? '').localeCompare(b.start_time ?? ''),
	duration: (a, b) => (b.duration_seconds ?? 0) - (a.duration_seconds ?? 0),
	cost: (a, b) => (b.total_cost ?? 0) - (a.total_cost ?? 0)
};

/** Agents by type with each group's cost and active time; the biggest group first, Other last */
export function groupAgents(agents: SubagentSummary[], sort: AgentSort = 'started'): AgentGroup[] {
	const groups = new Map<string, SubagentSummary[]>();
	for (const agent of agents) {
		const type = agent.subagent_type || OTHER;
		groups.set(type, [...(groups.get(type) ?? []), agent]);
	}
	return [...groups.entries()]
		.map(([type, list]) => ({
			type,
			agents: list.toSorted(byKey[sort]),
			cost: list.reduce((n, a) => n + (a.total_cost ?? 0), 0),
			seconds: list.reduce((n, a) => n + (a.duration_seconds ?? 0), 0)
		}))
		.toSorted(
			(a, b) =>
				Number(a.type === OTHER) - Number(b.type === OTHER) ||
				b.agents.length - a.agents.length ||
				a.type.localeCompare(b.type)
		);
}
