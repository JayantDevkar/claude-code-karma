<script lang="ts">
	import { Code } from 'lucide-svelte';
	import { parseMcpTool, parseBuiltinTool } from '$lib/utils/mcp';
	import { toolRows, toolSources, type ToolRow } from '$lib/utils/tool-groups';
	import type { ToolUsage } from '$lib/api-types';

	interface Props {
		tools: ToolUsage[];
		totalCalls?: number;
		class?: string;
		/** Rows shown per source before "more" */
		initialLimit?: number;
	}

	let { tools, totalCalls, class: className = '', initialLimit = 10 }: Props = $props();

	const rows = $derived(toolRows(tools));
	const sources = $derived(toolSources(rows));
	const most = $derived(rows[0]?.count || 1);
	const calls = $derived(totalCalls ?? rows.reduce((n, r) => n + r.count, 0));
	// Sources the reader opened past their first rows
	let opened = $state<Record<string, boolean>>({});

	// The tool's own page: an MCP tool under its server, a built-in under its category
	function toolHref(row: ToolRow): string | null {
		const tool = parseMcpTool(row.name) ?? parseBuiltinTool(row.name);
		return tool
			? `/mcp/${encodeURIComponent(tool.server)}/${encodeURIComponent(tool.shortName)}`
			: null;
	}

	function sourceHref(group: { tools: ToolRow[] }): string | null {
		const server = parseMcpTool(group.tools[0]?.name ?? '')?.server;
		return server ? `/mcp/${encodeURIComponent(server)}` : null;
	}
</script>

<div class="min-w-0 rounded-lg border border-[var(--border)] bg-[var(--bg-base)] p-4 {className}">
	<div class="mb-1 flex flex-wrap items-baseline justify-between gap-2">
		<h3 class="text-sm font-medium text-[var(--text-primary)]">Tool Usage</h3>
		{#if calls}
			<span class="text-xs tabular-nums text-[var(--text-muted)]"
				>{calls} calls · {rows.length} tools</span
			>
		{/if}
	</div>

	{#if rows.length === 0}
		<div class="py-8 text-center">
			<Code class="mx-auto h-8 w-8 text-[var(--text-muted)]" />
			<p class="mt-2 text-sm text-[var(--text-muted)]">No tools used</p>
		</div>
	{:else}
		{#each sources as group (group.source)}
			{@const href = sourceHref(group)}
			{@const shown = opened[group.source] ? group.tools : group.tools.slice(0, initialLimit)}
			<h4 class="mt-4 text-xs font-medium text-[var(--text-secondary)]">
				{#if href}
					<a {href} class="hover:text-[var(--accent)] hover:underline">{group.source}</a>
				{:else}
					{group.source}
				{/if}
				<span class="font-normal text-[var(--text-muted)]"
					>· {group.tools.length}
					{group.tools.length === 1 ? 'tool' : 'tools'}, {group.calls}
					{group.calls === 1 ? 'call' : 'calls'}</span
				>
			</h4>
			<ul class="mt-2 space-y-1.5">
				{#each shown as row (row.name)}
					{@const rowHref = toolHref(row)}
					<li
						class="grid grid-cols-[minmax(0,16rem)_minmax(3rem,1fr)_3rem] items-center gap-3 text-xs"
						title={row.name}
					>
						{#if rowHref}
							<a
								href={rowHref}
								class="truncate font-medium text-[var(--text-primary)] hover:text-[var(--accent)] hover:underline"
								>{row.label}</a
							>
						{:else}
							<span class="truncate font-medium text-[var(--text-primary)]"
								>{row.label}</span
							>
						{/if}
						<span
							class="h-1.5 overflow-hidden rounded-full bg-[var(--bg-muted)]"
							aria-hidden="true"
						>
							<span
								class="block h-full rounded-full bg-[var(--accent)]/60"
								style="width: {Math.max(2, (row.count / most) * 100)}%"
							></span>
						</span>
						<span class="text-right tabular-nums text-[var(--text-secondary)]"
							>{row.count}</span
						>
					</li>
				{/each}
			</ul>
			{#if group.tools.length > initialLimit}
				<button
					type="button"
					class="mt-2 text-xs font-medium text-[var(--accent)] hover:underline"
					aria-expanded={!!opened[group.source]}
					onclick={() => (opened = { ...opened, [group.source]: !opened[group.source] })}
				>
					{opened[group.source]
						? 'Show fewer'
						: `Show ${group.tools.length - initialLimit} more from ${group.source}`}
				</button>
			{/if}
		{/each}
	{/if}
</div>
