<script lang="ts">
	import { ChevronDown, ChevronRight } from 'lucide-svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import type { SubagentState, SubagentSummary } from '$lib/api-types';
	import { formatCost, formatDuration } from '$lib/utils';
	import { buildAgentHref, getAgentLabel } from '$lib/utils/agent-identity';
	import {
		agentStatus,
		firstLine,
		groupAgents,
		type AgentSort,
		type StatusTone
	} from '$lib/utils/subagent-table';
	import { MediaQuery } from 'svelte/reactivity';
	import ModelBadge from '$lib/components/ModelBadge.svelte';
	import { agentModels, countModels } from '$lib/utils/model-names';
	import SubagentTypeBadge from './SubagentTypeBadge.svelte';

	interface Props {
		agents: SubagentSummary[];
		projectEncoded?: string;
		sessionSlug?: string;
		liveSubagents?: Record<string, SubagentState>;
	}

	let { agents, projectEncoded, sessionSlug, liveSubagents = {} }: Props = $props();

	// Small sessions open every group; a session with many agents opens to the group totals
	const OPEN_ALL_UP_TO = 40;

	let sort = $state<AgentSort>('started');
	const groups = $derived(groupAgents(agents, sort));
	const openAll = $derived(groups.length === 1 || agents.length <= OPEN_ALL_UP_TO);
	// Groups the reader toggled away from the default
	const toggled = new SvelteSet<string>();

	function isOpen(type: string): boolean {
		return openAll !== toggled.has(type);
	}

	function toggle(type: string) {
		if (toggled.has(type)) toggled.delete(type);
		else toggled.add(type);
	}

	function sortBy(key: AgentSort) {
		sort = sort === key ? 'started' : key;
	}

	// A phone keeps agent, model and cost; the task and any trouble move under the agent's name
	const wide = new MediaQuery('min-width: 768px', true);
	const columns = $derived(wide.current ? 7 : 3);

	const TONES: Record<StatusTone, string> = {
		live: 'bg-[var(--success-subtle)] text-[var(--success)]',
		warn: 'bg-[var(--warning-subtle)] text-[var(--warning)]',
		error: 'bg-[var(--error-subtle)] text-[var(--error)]',
		muted: 'bg-[var(--bg-muted)] text-[var(--text-secondary)]'
	};
</script>

{#snippet sortHeader(key: AgentSort, label: string)}
	<th class="px-3 py-2 text-right font-medium" aria-sort={sort === key ? 'descending' : 'none'}>
		<button
			type="button"
			class="hover:text-[var(--text-primary)] {sort === key
				? 'text-[var(--text-primary)]'
				: ''}"
			title={sort === key
				? 'Back to the order they started'
				: `Most ${label.toLowerCase()} first`}
			onclick={() => sortBy(key)}
		>
			{label}{sort === key ? ' ↓' : ''}
		</button>
	</th>
{/snippet}

{#snippet statusPill(status: { tone: StatusTone; label: string })}
	<span
		class="inline-block rounded-full px-2 py-0.5 text-xs whitespace-nowrap {TONES[status.tone]}"
		>{status.label}</span
	>
{/snippet}

<div class="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--bg-base)]">
	<table class="w-full table-fixed text-sm md:min-w-[58rem]">
		<colgroup>
			{#if wide.current}
				<col class="w-[10rem]" />
				<col class="w-[7rem]" />
				<col />
				<col class="w-[7rem]" />
				<col class="w-[5.5rem]" />
				<col class="w-[5rem]" />
				<col />
			{:else}
				<col />
				<col class="w-[6.5rem]" />
				<col class="w-[5rem]" />
			{/if}
		</colgroup>
		<thead>
			<tr class="border-b border-[var(--border)] text-left text-xs text-[var(--text-muted)]">
				<th class="px-4 py-2 font-medium">Agent</th>
				<th class="px-3 py-2 font-medium">Model</th>
				{#if wide.current}<th class="px-3 py-2 font-medium">Task</th>{/if}
				{#if wide.current}
					<th class="px-3 py-2 font-medium">Status</th>
					{@render sortHeader('duration', 'Active')}
				{/if}
				{@render sortHeader('cost', 'Cost')}
				{#if wide.current}<th class="px-3 py-2 font-medium">Result</th>{/if}
			</tr>
		</thead>
		{#each groups as group (group.type)}
			{@const open = isOpen(group.type)}
			{@const running = group.agents.filter(
				(a) => liveSubagents[a.agent_id]?.status === 'running'
			).length}
			<tbody class="border-b border-[var(--border)] last:border-0">
				<tr class="bg-[var(--bg-subtle)]">
					<td colspan={columns} class="p-0">
						<button
							type="button"
							class="flex w-full flex-wrap items-center gap-2 px-4 py-2 text-left text-xs text-[var(--text-muted)] hover:bg-[var(--bg-muted)]"
							aria-expanded={open}
							onclick={() => toggle(group.type)}
						>
							{#if open}<ChevronDown size={14} />{:else}<ChevronRight
									size={14}
								/>{/if}
							<SubagentTypeBadge type={group.type} size="sm" />
							<span>
								{group.agents.length}
								{group.agents.length === 1 ? 'agent' : 'agents'} · {formatCost(
									group.cost
								)} ·
								{formatDuration(group.seconds)} active
							</span>
							<!-- With many agents the groups start closed, so the models are named here too -->
							{#each countModels(group.agents) as { model, count } (model)}
								<ModelBadge models={[model]} {count} />
							{/each}
							{#if running > 0}
								<span class="font-medium text-[var(--success)]"
									>· {running} running</span
								>
							{/if}
						</button>
					</td>
				</tr>
				{#if open}
					{#each group.agents as agent (agent.agent_id)}
						{@const label = getAgentLabel(agent)}
						<!-- An unnamed agent's label is its type, which the group row already says: show its id -->
						{@const shown = label.secondary ?? label.label}
						{@const href = buildAgentHref(projectEncoded, sessionSlug, agent.agent_id)}
						{@const status = agentStatus(agent, liveSubagents[agent.agent_id])}
						{@const task = agent.description || firstLine(agent.initial_prompt)}
						{@const result = firstLine(agent.result)}
						<tr
							class="border-t border-[var(--border)] align-top hover:bg-[var(--bg-subtle)]"
						>
							<td class="truncate px-4 py-2.5" title={agent.agent_id}>
								{#if href}
									<a
										{href}
										class="font-medium text-[var(--text-primary)] hover:text-[var(--accent)] hover:underline {label.secondary
											? 'font-mono text-xs'
											: ''}">{shown}</a
									>
								{:else}
									<span
										class="font-medium text-[var(--text-primary)] {label.secondary
											? 'font-mono text-xs'
											: ''}">{shown}</span
									>
								{/if}
								{#if !wide.current && status.tone !== 'muted'}
									<div class="mt-1">{@render statusPill(status)}</div>
								{/if}
								{#if !wide.current && task}
									<div class="truncate text-xs text-[var(--text-muted)]">
										{task}
									</div>
								{/if}
							</td>
							<td class="px-3 py-2.5">
								{#if agentModels(agent).length > 0}
									<ModelBadge models={agentModels(agent)} />
								{:else}
									<span class="text-[var(--text-muted)]">—</span>
								{/if}
							</td>
							{#if wide.current}
								<td
									class="truncate px-3 py-2.5 text-[var(--text-secondary)]"
									title={task}
								>
									{task || '—'}
								</td>
								<td class="px-3 py-2.5">
									{@render statusPill(status)}
								</td>
								<td
									class="px-3 py-2.5 text-right tabular-nums text-[var(--text-secondary)]"
								>
									{agent.duration_seconds != null
										? formatDuration(agent.duration_seconds)
										: '—'}
								</td>
							{/if}
							<td
								class="px-3 py-2.5 text-right tabular-nums text-[var(--text-secondary)]"
							>
								{agent.total_cost != null ? formatCost(agent.total_cost) : '—'}
							</td>
							{#if wide.current}
								<td
									class="truncate px-3 py-2.5 {result
										? 'text-[var(--text-secondary)]'
										: 'text-[var(--text-muted)]'}"
									title={result}
								>
									{result || '—'}
								</td>
							{/if}
						</tr>
					{/each}
				{/if}
			</tbody>
		{/each}
	</table>
</div>
