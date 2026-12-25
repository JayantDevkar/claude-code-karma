<script lang="ts">
	import {
		FileIcon,
		FilePlusIcon,
		FilePenIcon,
		FileMinusIcon,
		SearchIcon,
		BotIcon,
		UserIcon,
		ChevronUp,
		ChevronDown,
		Copy,
		ExternalLink
	} from 'lucide-svelte';
	import type { FileActivity, FileOperation } from '$lib/api-types';
	import { formatDate, formatDisplayPath, copyToClipboard } from '$lib/utils';
	import { getAgentIdentityColors, getAgentLabel } from '$lib/utils/agent-identity';
	import SegmentedControl from '$lib/components/ui/SegmentedControl.svelte';

	interface Props {
		activities: FileActivity[];
		projectPath?: string | null;
		/** Current agent ID - when set, activities from this agent won't show subagent badges */
		currentAgentId?: string | null;
		/** Map of agent_id to subagent_type for color lookup */
		subagentTypes?: Record<string, string | null>;
		/** Map of agent_id to the agent's name and colour, when the session's subagents are loaded */
		subagentIdentities?: Record<string, { name?: string | null; color?: string | null }>;
		class?: string;
	}

	let {
		activities,
		projectPath = null,
		currentAgentId = null,
		subagentTypes = {},
		subagentIdentities = {},
		class: className = ''
	}: Props = $props();

	type View = 'files' | 'log';
	type LogSortField = 'timestamp' | 'path' | 'operation' | 'actor';
	type FileSortField = 'path' | 'changes' | 'last';
	type SortOrder = 'asc' | 'desc';

	let view = $state<View>('files');
	let logSortField = $state<LogSortField>('timestamp');
	let logSortOrder = $state<SortOrder>('asc');
	let fileSortField = $state<FileSortField>('changes');
	let fileSortOrder = $state<SortOrder>('desc');
	let filterQuery = $state('');

	const viewOptions = [
		{ value: 'files', label: 'By file' },
		{ value: 'log', label: 'All operations' }
	];

	// Toast state for copy feedback
	let showToast = $state(false);
	let toastMessage = $state('');

	// Operation icons and colors
	const operationConfig: Record<
		FileOperation,
		{ icon: typeof FileIcon; color: string; bgColor: string }
	> = {
		read: { icon: FileIcon, color: 'text-blue-400', bgColor: 'bg-blue-500/20' },
		write: { icon: FilePlusIcon, color: 'text-green-400', bgColor: 'bg-green-500/20' },
		edit: { icon: FilePenIcon, color: 'text-yellow-400', bgColor: 'bg-yellow-500/20' },
		delete: { icon: FileMinusIcon, color: 'text-red-400', bgColor: 'bg-red-500/20' },
		search: { icon: SearchIcon, color: 'text-purple-400', bgColor: 'bg-purple-500/20' }
	};

	// The file name is what tells rows apart, so it is never cut; the folder is shortened from the front
	function splitPath(path: string): { name: string; dir: string } {
		const shown = formatDisplayPath(path, projectPath);
		const cut = shown.lastIndexOf('/');
		if (cut < 0) return { name: shown, dir: '' };
		return { name: shown.slice(cut + 1) || shown, dir: shortenDir(shown.slice(0, cut)) };
	}

	function shortenDir(dir: string, max = 44): string {
		if (dir.length <= max) return dir;
		const parts = dir.split('/');
		let kept = '';
		for (let i = parts.length - 1; i >= 0; i--) {
			const next = kept ? `${parts[i]}/${kept}` : parts[i];
			if (next.length + 2 > max) break;
			kept = next;
		}
		return kept ? `…/${kept}` : `…${dir.slice(-(max - 1))}`;
	}

	let filtered = $derived.by(() => {
		if (!filterQuery) return activities;
		const q = filterQuery.toLowerCase();
		return activities.filter(
			(a) =>
				a.path.toLowerCase().includes(q) ||
				a.actor.toLowerCase().includes(q) ||
				a.operation.toLowerCase().includes(q) ||
				a.tool_name.toLowerCase().includes(q)
		);
	});

	let sortedActivities = $derived.by(() => {
		return [...filtered].sort((a, b) => {
			let cmp = 0;
			switch (logSortField) {
				case 'timestamp':
					cmp = new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime();
					break;
				case 'path':
					cmp = a.path.localeCompare(b.path);
					break;
				case 'operation':
					cmp = a.operation.localeCompare(b.operation);
					break;
				case 'actor':
					cmp = a.actor.localeCompare(b.actor);
					break;
			}
			return logSortOrder === 'asc' ? cmp : -cmp;
		});
	});

	interface FileRow {
		path: string;
		counts: Record<FileOperation, number>;
		changes: number;
		last: string;
		actors: FileActivity[];
	}

	let fileRows = $derived.by<FileRow[]>(() => {
		const byPath = new Map<string, FileRow>();
		for (const a of filtered) {
			let row = byPath.get(a.path);
			if (!row) {
				row = {
					path: a.path,
					counts: { read: 0, write: 0, edit: 0, delete: 0, search: 0 },
					changes: 0,
					last: a.timestamp,
					actors: []
				};
				byPath.set(a.path, row);
			}
			row.counts[a.operation] = (row.counts[a.operation] || 0) + 1;
			if (a.operation === 'write' || a.operation === 'edit' || a.operation === 'delete') {
				row.changes++;
			}
			if (Date.parse(a.timestamp) > Date.parse(row.last)) row.last = a.timestamp;
			if (!row.actors.some((x) => x.actor === a.actor)) row.actors.push(a);
		}
		return [...byPath.values()].sort((a, b) => {
			let cmp = 0;
			switch (fileSortField) {
				case 'path':
					cmp = a.path.localeCompare(b.path);
					break;
				case 'changes': {
					cmp = a.changes - b.changes;
					if (cmp === 0) cmp = Date.parse(a.last) - Date.parse(b.last);
					break;
				}
				case 'last':
					cmp = Date.parse(a.last) - Date.parse(b.last);
					break;
			}
			return fileSortOrder === 'asc' ? cmp : -cmp;
		});
	});

	let changedFiles = $derived(fileRows.filter((r) => r.changes > 0).length);

	function handleLogSort(field: LogSortField) {
		if (logSortField === field) {
			logSortOrder = logSortOrder === 'asc' ? 'desc' : 'asc';
		} else {
			logSortField = field;
			logSortOrder = 'asc';
		}
	}

	function handleFileSort(field: FileSortField) {
		if (fileSortField === field) {
			fileSortOrder = fileSortOrder === 'asc' ? 'desc' : 'asc';
		} else {
			fileSortField = field;
			fileSortOrder = field === 'path' ? 'asc' : 'desc';
		}
	}

	async function handleCopyPath(path: string) {
		const success = await copyToClipboard(path);
		if (success) {
			toastMessage = 'Path copied to clipboard';
			showToast = true;
			setTimeout(() => {
				showToast = false;
			}, 2000);
		}
	}

	function handleOpenInEditor(path: string) {
		// Use VS Code protocol to open file
		window.open(`vscode://file/${path}`, '_blank');
	}
</script>

{#snippet sortHeader(label: string, active: boolean, order: SortOrder, onclick: () => void)}
	<th class="px-4 py-3 text-left text-xs font-medium text-[var(--text-muted)]">
		<button
			type="button"
			{onclick}
			class="flex items-center gap-1 hover:text-[var(--text-primary)] transition-colors"
		>
			{label}
			{#if active}
				{#if order === 'asc'}
					<ChevronUp class="h-4 w-4" />
				{:else}
					<ChevronDown class="h-4 w-4" />
				{/if}
			{/if}
		</button>
	</th>
{/snippet}

{#snippet pathCell(path: string)}
	{@const parts = splitPath(path)}
	<div class="flex min-w-0 items-baseline gap-2" title={path}>
		<span
			class="max-w-full shrink-0 truncate font-mono text-xs font-medium text-[var(--text-primary)]"
			>{parts.name}</span
		>
		{#if parts.dir}
			<span class="min-w-0 truncate font-mono text-xs text-[var(--text-muted)]"
				>{parts.dir}</span
			>
		{/if}
	</div>
{/snippet}

{#snippet actorCell(activity: FileActivity, compact = false)}
	<div class="flex min-w-0 items-center gap-1.5">
		{#if activity.actor_type === 'subagent' && (!currentAgentId || activity.actor !== currentAgentId)}
			{@const identity = {
				agent_id: activity.actor,
				subagent_type: subagentTypes[activity.actor],
				...subagentIdentities[activity.actor]
			}}
			{@const colorVars = getAgentIdentityColors(identity)}
			{@const agentLabel = getAgentLabel(identity)}
			<!-- Show subagent badge for nested subagents (not the current agent being viewed) -->
			<BotIcon class="h-3.5 w-3.5 shrink-0" style="color: {colorVars.color}" />
			<span
				class="text-xs {compact ? 'min-w-0 truncate' : '[overflow-wrap:anywhere]'}"
				style="color: {colorVars.color}"
				title={activity.actor}
				>{agentLabel.label}{#if agentLabel.secondary}<span
						class="ml-1 text-[10px] opacity-75">{agentLabel.secondary}</span
					>{/if}</span
			>
		{:else}
			<!-- Show main/session style for current agent or main session activities -->
			<UserIcon class="h-3.5 w-3.5 text-[var(--text-muted)]" />
			<span class="text-xs text-[var(--text-muted)]">{activity.actor}</span>
		{/if}
	</div>
{/snippet}

{#snippet rowActions(path: string)}
	<div class="flex items-center gap-1">
		<button
			onclick={() => handleCopyPath(path)}
			class="p-1.5 rounded text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-muted)] transition-colors"
			title="Copy path"
			aria-label="Copy path"
		>
			<Copy class="h-3.5 w-3.5" />
		</button>
		<button
			onclick={() => handleOpenInEditor(path)}
			class="p-1.5 rounded text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-muted)] transition-colors"
			title="Open in Editor"
			aria-label="Open in editor"
		>
			<ExternalLink class="h-3.5 w-3.5" />
		</button>
	</div>
{/snippet}

{#snippet opChip(op: FileOperation, count: number, word: string)}
	{@const config = operationConfig[op]}
	<span
		class="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs whitespace-nowrap {config.bgColor} {config.color}"
	>
		{count}
		{count === 1 ? word : `${word}s`}
	</span>
{/snippet}

<div
	class="
		rounded-lg border border-[var(--border)]
		bg-[var(--bg-subtle)]
		{className}
	"
>
	<!-- Header with view switch and search -->
	<div class="border-b border-[var(--border)] p-4">
		<div class="flex flex-wrap items-center gap-3">
			<SegmentedControl
				options={viewOptions}
				value={view}
				size="sm"
				aria-label="File activity view"
				onchange={(v) => {
					if (v === 'files' || v === 'log') view = v;
				}}
			/>
			<div class="relative min-w-[12rem] flex-1">
				<SearchIcon
					class="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]"
				/>
				<input
					type="text"
					aria-label="Filter file activity"
					placeholder="Filter by path, actor, or operation..."
					bind:value={filterQuery}
					class="
						w-full rounded-md border border-[var(--border)]
						bg-[var(--bg-base)]
						py-2 pl-10 pr-4 text-sm
						focus:outline-none focus:ring-2 focus:ring-[var(--accent)]
						placeholder:text-[var(--text-faint)]
					"
				/>
			</div>
			<span class="text-sm text-[var(--text-muted)] whitespace-nowrap">
				{#if view === 'files'}
					{fileRows.length}
					{fileRows.length === 1 ? 'file' : 'files'} · {changedFiles} changed
				{:else}
					{sortedActivities.length}
					{sortedActivities.length === 1 ? 'operation' : 'operations'}
				{/if}
			</span>
		</div>
	</div>

	<!-- Table (relative so the sr-only headers stay inside the scroller) -->
	<div class="relative overflow-x-auto">
		{#if view === 'files'}
			<table class="w-full min-w-[64rem] table-fixed">
				<colgroup>
					<col />
					<col class="w-[11rem]" />
					<col class="w-[10rem]" />
					<col class="w-[9rem]" />
					<col class="w-[12rem]" />
					<col class="w-[5.5rem]" />
				</colgroup>
				<thead>
					<tr class="border-b border-[var(--border)] bg-[var(--bg-muted)]/30">
						{@render sortHeader('File', fileSortField === 'path', fileSortOrder, () =>
							handleFileSort('path')
						)}
						{@render sortHeader(
							'Changes',
							fileSortField === 'changes',
							fileSortOrder,
							() => handleFileSort('changes')
						)}
						<th
							class="px-4 py-3 text-left text-xs font-medium text-[var(--text-muted)]"
						>
							Looked at
						</th>
						{@render sortHeader(
							'Last touched',
							fileSortField === 'last',
							fileSortOrder,
							() => handleFileSort('last')
						)}
						<th
							class="px-4 py-3 text-left text-xs font-medium text-[var(--text-muted)]"
						>
							By
						</th>
						<th class="px-4 py-3"><span class="sr-only">Actions</span></th>
					</tr>
				</thead>
				<tbody>
					{#each fileRows as row (row.path)}
						<tr
							class="border-b border-[var(--border)] last:border-0 hover:bg-[var(--bg-muted)]/20"
						>
							<td class="px-4 py-2.5">{@render pathCell(row.path)}</td>
							<td class="px-4 py-2.5">
								<div class="flex flex-wrap gap-1">
									{#if row.counts.write}{@render opChip(
											'write',
											row.counts.write,
											'write'
										)}{/if}
									{#if row.counts.edit}{@render opChip(
											'edit',
											row.counts.edit,
											'edit'
										)}{/if}
									{#if row.counts.delete}{@render opChip(
											'delete',
											row.counts.delete,
											'delete'
										)}{/if}
									{#if !row.changes}<span class="text-xs text-[var(--text-faint)]"
											>—</span
										>{/if}
								</div>
							</td>
							<td class="px-4 py-2.5 text-xs text-[var(--text-muted)]">
								{[
									row.counts.read
										? `${row.counts.read} ${row.counts.read === 1 ? 'read' : 'reads'}`
										: '',
									row.counts.search
										? `${row.counts.search} ${row.counts.search === 1 ? 'search' : 'searches'}`
										: ''
								]
									.filter(Boolean)
									.join(' · ') || '—'}
							</td>
							<td
								class="whitespace-nowrap px-4 py-2.5 text-xs text-[var(--text-muted)]"
							>
								{formatDate(row.last)}
							</td>
							<td class="px-4 py-2.5">
								<div class="flex min-w-0 items-center gap-2">
									{@render actorCell(row.actors[0], true)}
									{#if row.actors.length > 1}
										<span
											class="shrink-0 text-xs text-[var(--text-muted)]"
											title={row.actors.map((a) => a.actor).join(', ')}
											>+{row.actors.length - 1} more</span
										>
									{/if}
								</div>
							</td>
							<td class="px-4 py-2.5">{@render rowActions(row.path)}</td>
						</tr>
					{:else}
						<tr>
							<td
								colspan="6"
								class="px-4 py-8 text-center text-sm text-[var(--text-muted)]"
							>
								No file activity found
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		{:else}
			<table class="w-full min-w-[46rem] table-fixed">
				<colgroup>
					<col class="w-[9.5rem]" />
					<col class="w-[8rem]" />
					<col />
					<col class="w-[12rem]" />
					<col class="w-[5.5rem]" />
				</colgroup>
				<thead>
					<tr class="border-b border-[var(--border)] bg-[var(--bg-muted)]/30">
						{@render sortHeader(
							'Time',
							logSortField === 'timestamp',
							logSortOrder,
							() => handleLogSort('timestamp')
						)}
						{@render sortHeader(
							'Operation',
							logSortField === 'operation',
							logSortOrder,
							() => handleLogSort('operation')
						)}
						{@render sortHeader('File', logSortField === 'path', logSortOrder, () =>
							handleLogSort('path')
						)}
						{@render sortHeader('Actor', logSortField === 'actor', logSortOrder, () =>
							handleLogSort('actor')
						)}
						<th class="px-4 py-3"><span class="sr-only">Actions</span></th>
					</tr>
				</thead>
				<tbody>
					{#each sortedActivities as activity, i (i)}
						{@const config =
							operationConfig[activity.operation] || operationConfig.read}
						<tr
							class="border-b border-[var(--border)] last:border-0 hover:bg-[var(--bg-muted)]/20"
						>
							<td
								class="whitespace-nowrap px-4 py-2.5 text-xs text-[var(--text-muted)]"
							>
								{formatDate(activity.timestamp)}
							</td>
							<td class="px-4 py-2.5">
								<span
									class="inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs capitalize {config.bgColor} {config.color}"
									title="via {activity.tool_name}"
								>
									<config.icon class="h-3.5 w-3.5" />
									{activity.operation}
								</span>
							</td>
							<td class="px-4 py-2.5">{@render pathCell(activity.path)}</td>
							<td class="px-4 py-2.5">{@render actorCell(activity)}</td>
							<td class="px-4 py-2.5">{@render rowActions(activity.path)}</td>
						</tr>
					{:else}
						<tr>
							<td
								colspan="5"
								class="px-4 py-8 text-center text-sm text-[var(--text-muted)]"
							>
								No file activity found
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		{/if}
	</div>
</div>

<!-- Toast notification -->
{#if showToast}
	<div
		class="
			fixed bottom-4 left-1/2 -translate-x-1/2
			px-4 py-2
			bg-[var(--text-primary)]
			text-[var(--bg-base)]
			text-sm font-medium
			rounded-lg
			shadow-lg
			animate-slide-up
		"
	>
		{toastMessage}
	</div>
{/if}
