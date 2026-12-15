<script lang="ts">
	import {
		Check,
		Circle,
		FolderGit2,
		GitBranch,
		GitMerge,
		GitPullRequest,
		GitPullRequestClosed,
		TriangleAlert,
		X
	} from 'lucide-svelte';
	import type { WorkBranch, WorkStage, WorkTicket } from '$lib/api-types';
	import { isMissingBranch, isWorktreePath, shortWhere, ticketBranches } from '$lib/utils/works';
	import { railStops, stageDate, type RailStop } from '$lib/utils/works-chain';

	interface Props {
		ticket: WorkTicket;
		/** local-agent joined the record; without it branches and PRs were not read */
		joined: boolean;
		/** The ticket's stages were not read */
		unread: boolean;
	}

	let { ticket, joined, unread }: Props = $props();

	const branches = $derived(ticketBranches(ticket, joined));
	// One branch speaks for the ticket; with several, each answers for itself
	const own = (b: WorkBranch): WorkStage[] =>
		branches.length > 1 && b.stages.length ? b.stages : ticket.stages;

	/** GitHub's three PR states, read from local-agent's words */
	function prState(pr: string): { word: string; icon: typeof GitMerge; tone: string } | null {
		if (!pr) return null;
		if (/merged/i.test(pr))
			return {
				word: 'Merged',
				icon: GitMerge,
				tone: 'bg-[var(--accent)] text-[var(--bg-base)]'
			};
		if (/closed/i.test(pr))
			return {
				word: 'Closed',
				icon: GitPullRequestClosed,
				tone: 'bg-[var(--text-secondary)] text-[var(--bg-base)]'
			};
		return {
			word: 'Open',
			icon: GitPullRequest,
			tone: 'bg-[var(--success)] text-[var(--bg-base)]'
		};
	}
	const prNumber = (pr: string) => pr.match(/#\d+/)?.[0] ?? '';

	const STEP: Record<string, string> = {
		branch: 'Branch pushed',
		pr: 'Pull request opened',
		dev: 'On dev',
		main: 'On main'
	};
	function said(stop: RailStop): string {
		if (stop.state === 'lost') return `${stop.date}, ${stop.note || 'since lost'}`;
		if (stop.state === 'hollow') return 'skipped, or not recorded';
		if (stop.state === 'empty') return 'not yet';
		return stop.note === 'first seen' ? `first seen ${stop.date}` : stop.date;
	}

	const KEPT: Record<string, string> = {
		gone: 'branch deleted',
		history: 'only in history',
		origin: 'only on origin'
	};
</script>

{#snippet steps(stages: WorkStage[])}
	<ol class="mt-2.5 space-y-1">
		{#each railStops(stages) as stop (stop.stage)}
			<li class="flex items-center gap-2.5 text-sm">
				<span
					class="flex h-5 w-5 shrink-0 items-center justify-center rounded-full {stop.state ===
					'filled'
						? 'bg-[var(--text-primary)] text-[var(--bg-base)]'
						: stop.state === 'lost'
							? 'bg-[var(--error-subtle)] text-[var(--error)]'
							: 'text-[var(--border)]'}"
					aria-hidden="true"
				>
					{#if stop.state === 'filled'}<Check
							size={12}
							strokeWidth={3}
						/>{:else if stop.state === 'lost'}<X
							size={12}
							strokeWidth={3}
						/>{:else}<Circle size={14} strokeWidth={2} />{/if}
				</span>
				<span
					class={stop.state === 'filled' || stop.state === 'lost'
						? 'text-[var(--text-primary)]'
						: 'text-[var(--text-secondary)]'}>{STEP[stop.stage]}</span
				>
				<span
					class="ml-auto text-xs tabular-nums {stop.state === 'lost'
						? 'text-[var(--error)]'
						: 'text-[var(--text-secondary)]'}">{said(stop)}</span
				>
			</li>
		{/each}
	</ol>
{/snippet}

<section aria-label="Where it stands" class="space-y-3">
	{#if unread}
		<p class="text-sm text-[var(--text-secondary)]">Where this ticket got was not read</p>
	{:else if !branches.length && !ticket.kept_branches.length}
		<p class="text-sm text-[var(--text-secondary)]">
			{joined ? 'No branch yet' : 'Branches not read'}
		</p>
	{/if}
	{#each branches as b (b.name)}
		{@const pr = prState(b.pr)}
		<div data-branch={b.name} class="rounded-lg border border-[var(--border)] p-3.5">
			<div class="flex flex-wrap items-center gap-2">
				{#if pr}
					<span
						class="inline-flex h-6 items-center gap-1 rounded-full px-2.5 text-xs font-semibold {pr.tone}"
						><pr.icon size={13} aria-hidden="true" />{pr.word}</span
					>
					{#if prNumber(b.pr)}<span class="text-sm text-[var(--text-secondary)]"
							>{prNumber(b.pr)}</span
						>{/if}
				{:else}
					<span
						class="inline-flex h-6 items-center rounded-full border border-[var(--border)] px-2.5 text-xs text-[var(--text-secondary)]"
						>No PR</span
					>
				{/if}
				<span
					class="inline-flex min-w-0 items-center gap-1 font-mono text-[13px] text-[var(--text-primary)] [overflow-wrap:anywhere]"
					><GitBranch
						size={13}
						class="shrink-0 text-[var(--text-secondary)]"
						aria-hidden="true"
					/>{b.name}</span
				>
				{#if b.repo && b.repo !== ticket.repo}<span
						class="text-xs text-[var(--text-secondary)]">in {b.repo}</span
					>{/if}
			</div>
			{#if b.where && isWorktreePath(b.where)}
				<p
					class="mt-1.5 flex min-w-0 items-center gap-1 text-xs text-[var(--text-secondary)]"
					title={b.where}
				>
					<FolderGit2 size={12} class="shrink-0" aria-hidden="true" /><span
						class="truncate font-mono">{shortWhere(b.where)}</span
					>
				</p>
			{:else if b.where && isMissingBranch(b.where)}
				<p class="mt-1.5 flex items-center gap-1 text-xs text-[var(--warning)]">
					<TriangleAlert size={12} class="shrink-0" aria-hidden="true" />{b.where}
				</p>
			{/if}
			{#if !unread}{@render steps(own(b))}{/if}
		</div>
	{/each}
	{#if ticket.kept_branches.length}
		<ul class="space-y-1 text-xs text-[var(--text-secondary)]">
			{#each ticket.kept_branches as k (k.name)}
				<li class="flex flex-wrap items-center gap-x-2">
					<span class="inline-flex items-center gap-1 font-mono"
						><GitBranch size={12} aria-hidden="true" />{k.name}</span
					>
					<span
						>{KEPT[k.mark] ?? k.mark}{k.mark === 'gone' && stageDate(k.gone_at)
							? ` ${stageDate(k.gone_at)}`
							: ''}{k.pr ? `, after ${k.pr}` : ''}</span
					>
				</li>
			{/each}
		</ul>
	{/if}
</section>
