import { cleanup, render, screen } from '@testing-library/svelte';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { SubagentState, SubagentSummary } from '$lib/api-types';
import SubagentTable from '$lib/components/subagents/SubagentTable.svelte';
import { agentStatus, firstLine, groupAgents } from '$lib/utils/subagent-table';

const agent = (over: Partial<SubagentSummary> = {}): SubagentSummary => ({
	agent_id: 'a1',
	slug: null,
	subagent_type: 'Explore',
	tools_used: {},
	message_count: 4,
	initial_prompt: 'Find the export job',
	...over
});

const live = (status: SubagentState['status']): SubagentState => ({
	agent_id: 'a1',
	agent_type: 'Explore',
	status,
	transcript_path: null,
	started_at: null,
	completed_at: null,
	duration_ms: null
});

describe('agentStatus', () => {
	it('prefers a live running state', () => {
		expect(agentStatus(agent({ result: 'done' }), live('running'))).toEqual({
			label: 'running',
			tone: 'live'
		});
	});

	it('names how an agent stopped short', () => {
		expect(agentStatus(agent({ ended_by: 'limit' })).label).toBe('usage limit');
		expect(agentStatus(agent({ ended_by: 'api_error' })).tone).toBe('error');
		expect(agentStatus(agent(), live('interrupted')).label).toBe('interrupted');
	});

	it('tells an answer from silence', () => {
		expect(agentStatus(agent({ result: 'All fine' })).label).toBe('done');
		expect(agentStatus(agent({ result: null })).label).toBe('no answer');
	});
});

describe('firstLine', () => {
	it('skips blank lines and markdown marks', () => {
		expect(firstLine('\n\n## **Summary**: the queue is empty\nmore')).toBe(
			'Summary: the queue is empty'
		);
		expect(firstLine(null)).toBe('');
	});
});

describe('groupAgents', () => {
	const agents = [
		agent({
			agent_id: 'e1',
			start_time: '2026-01-10T10:05:00Z',
			total_cost: 0.2,
			duration_seconds: 30
		}),
		agent({
			agent_id: 'e2',
			start_time: '2026-01-10T10:01:00Z',
			total_cost: 0.5,
			duration_seconds: 90
		}),
		agent({ agent_id: 'o1', subagent_type: null, total_cost: 1, duration_seconds: 10 }),
		agent({ agent_id: 'p1', subagent_type: 'Plan', total_cost: 2, duration_seconds: 60 })
	];

	it('puts the biggest group first, Other last, with totals', () => {
		const groups = groupAgents(agents);
		expect(groups.map((g) => [g.type, g.agents.length, g.cost, g.seconds])).toEqual([
			['Explore', 2, 0.7, 120],
			['Plan', 1, 2, 60],
			['Other', 1, 1, 10]
		]);
	});

	it('orders each group by start, or by duration or cost, longest first', () => {
		expect(groupAgents(agents)[0].agents.map((a) => a.agent_id)).toEqual(['e2', 'e1']);
		expect(groupAgents(agents, 'cost')[0].agents.map((a) => a.agent_id)).toEqual(['e2', 'e1']);
		expect(groupAgents(agents, 'duration')[0].agents.map((a) => a.agent_id)).toEqual([
			'e2',
			'e1'
		]);
	});
});

describe('SubagentTable on a phone', () => {
	afterEach(() => {
		cleanup();
		vi.unstubAllGlobals();
	});

	const phone = (over: Partial<SubagentSummary>) => {
		vi.stubGlobal('matchMedia', () => ({
			matches: false,
			addEventListener: () => {},
			removeEventListener: () => {}
		}));
		render(SubagentTable, { props: { agents: [agent(over)] } });
	};

	it('still says when an agent stopped short', () => {
		phone({ ended_by: 'limit', initial_prompt: null });
		expect(screen.getByText('usage limit')).toBeInTheDocument();
	});

	it('leaves a finished agent without a status', () => {
		phone({ result: 'All fine' });
		expect(screen.queryByText('done')).toBeNull();
		expect(screen.queryByText('Task')).toBeNull();
	});
});
