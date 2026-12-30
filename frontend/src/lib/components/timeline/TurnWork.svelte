<script lang="ts">
	import { ChevronRight } from 'lucide-svelte';
	import type { TimelineEvent } from '$lib/api-types';
	import { formatDate } from '$lib/utils';
	import { getEventConfig, getToolIcon } from './tool-icons';
	import { getDisplayTitle, getDisplaySummary, isEventExpandable } from './timeline-display';
	import {
		formatOffset,
		summarizeSteps,
		turnWork,
		type ConversationTurn
	} from './conversation-turns';

	interface Props {
		turn: ConversationTurn;
		/** How long the turn took, already worded */
		took: string | null;
		start: string;
		open: boolean;
		onToggle: () => void;
		onOpen: (id: string) => void;
		agentHref: (agentId: string) => string | null;
	}

	let { turn, took, start, open, onToggle, onOpen, agentHref }: Props = $props();

	const work = $derived(turnWork(turn));
	const tools = $derived(summarizeSteps(work.all).tools);

	function plural(count: number, word: string): string {
		return `${count} ${count === 1 ? word : `${word}s`}`;
	}

	// An intermediate reply reads as a row too; its whole text opens in the dialog
	function rowTitle(step: TimelineEvent): string {
		return step.event_type === 'response' ? 'Claude' : getDisplayTitle(step);
	}
</script>

{#snippet stepBody(step: TimelineEvent)}
	{@const config = getEventConfig(step.event_type)}
	{@const Icon =
		step.event_type === 'tool_call'
			? getToolIcon(step.metadata?.tool_name as string)
			: config.icon}
	{@const failed = step.metadata?.result_status === 'error'}
	{@const summary = getDisplaySummary(step)}
	<Icon class="h-3.5 w-3.5 shrink-0 {failed ? 'text-[var(--error)]' : config.color}" />
	<span class="shrink-0 font-medium">{rowTitle(step)}</span>
	{#if summary}
		<span class="min-w-0 truncate font-mono">{summary}</span>
	{/if}
	{#if failed}
		<span class="ml-auto shrink-0 text-[var(--error)]">error</span>
	{/if}
{/snippet}

<aside class="work" aria-label="What Claude did">
	{#if work.files.length}
		<h3>Changed {plural(work.files.length, 'file')}</h3>
		<ul>
			{#each work.files as file (file.path)}
				<li class="mono" title={file.path}>
					{file.label}{file.count > 1 ? ` ×${file.count}` : ''}
				</li>
			{/each}
		</ul>
	{:else}
		<h3>No file edits{work.subagents.length ? ' by Claude itself' : ''}</h3>
	{/if}

	{#if work.failedCommands.length}
		<h3 class="failed">{plural(work.failedCommands.length, 'command')} failed</h3>
		<ul>
			{#each work.failedCommands as call (call.id)}
				<li>
					<button type="button" class="item mono" onclick={() => onOpen(call.id)}>
						{call.summary || getDisplayTitle(call)}
					</button>
				</li>
			{/each}
		</ul>
	{/if}
	{#if work.otherErrors > 0}
		<h3 class="failed">{plural(work.otherErrors, 'other error')}</h3>
	{/if}

	{#if work.subagents.length}
		<h3>{plural(work.subagents.length, 'subagent')}</h3>
		<ul>
			{#each work.subagents as spawn (spawn.id)}
				{@const id = spawn.metadata?.spawned_agent_id}
				{@const href = id ? agentHref(id) : null}
				{@const name = spawn.summary || spawn.metadata?.subagent_type || 'Subagent'}
				<li>
					{#if href}
						<a class="item" {href}>{name}</a>
					{:else}
						<button type="button" class="item" onclick={() => onOpen(spawn.id)}>
							{name}
						</button>
					{/if}
				</li>
			{/each}
		</ul>
	{/if}

	{#if work.all.length}
		<button type="button" class="fold" aria-expanded={open} onclick={onToggle}>
			<ChevronRight size={14} class="shrink-0 {open ? 'rotate-90' : ''}" />
			<span>All {plural(work.all.length, 'step')}{took ? `, ${took}` : ''}</span>
		</button>
		{#if open}
			<p class="tools">{tools.map((t) => `${t.name} ×${t.count}`).join(' · ')}</p>
			<ol class="steps">
				{#each work.all as step, i (step.id)}
					{@const when = `${formatDate(step.timestamp)} (${formatOffset(step.timestamp, start)})`}
					{#if turn.answer && i === turn.steps.length}
						<li class="after">After the answer</li>
					{/if}
					<li>
						{#if isEventExpandable(step)}
							<button
								type="button"
								class="step"
								title={when}
								onclick={() => onOpen(step.id)}
							>
								{@render stepBody(step)}
							</button>
						{:else}
							<div class="step" title={when}>{@render stepBody(step)}</div>
						{/if}
					</li>
				{/each}
			</ol>
		{/if}
	{:else if took}
		<p class="tools">Took {took}</p>
	{/if}
</aside>

<style>
	.work {
		min-width: 0;
		padding-left: 20px;
		border-left: 1px solid var(--border);
		font-size: 13px;
		color: var(--text-secondary);
		overflow-wrap: anywhere;
	}

	h3 {
		margin-top: 12px;
		font-weight: 600;
		color: var(--text-primary);
	}

	h3:first-child {
		margin-top: 0;
	}

	.failed {
		color: var(--error);
	}

	.mono {
		font-family: var(--font-mono);
		font-size: 12px;
	}

	li {
		padding: 1px 0;
	}

	.item {
		display: -webkit-box;
		-webkit-box-orient: vertical;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		overflow: hidden;
		min-height: 24px;
		width: 100%;
		text-align: left;
		cursor: pointer;
	}

	.item:hover {
		color: var(--text-primary);
		text-decoration: underline;
	}

	.fold {
		display: flex;
		align-items: center;
		gap: 6px;
		min-height: 32px;
		margin-top: 8px;
		text-align: left;
		cursor: pointer;
	}

	.fold:hover {
		color: var(--text-primary);
	}

	.tools {
		margin: 2px 0 4px;
		font-size: 12px;
	}

	.step {
		display: flex;
		width: 100%;
		min-width: 0;
		min-height: 24px;
		align-items: center;
		gap: 6px;
		padding: 2px 4px;
		border-radius: var(--radius-sm);
		font-size: 12px;
		text-align: left;
	}

	button.step {
		cursor: pointer;
	}

	button.step:hover {
		background: var(--bg-subtle);
	}

	.after {
		margin-top: 6px;
		font-weight: 600;
		font-size: 12px;
	}

	@container turns (max-width: 680px) {
		.work {
			padding-left: 0;
			border-left: 0;
		}

		/* Nothing under 14px on a phone */
		.work,
		.mono,
		.tools,
		.step,
		.after {
			font-size: 14px;
		}
	}
</style>
