<script lang="ts">
	import { untrack } from 'svelte';
	import { ChevronRight } from 'lucide-svelte';
	import type { TimelineEvent } from '$lib/api-types';
	import { formatDate } from '$lib/utils';
	import { getEventConfig, getToolIcon } from './tool-icons';
	import { getDisplayTitle, getDisplaySummary, isEventExpandable } from './timeline-display';
	import {
		formatOffset,
		isEmptyReply,
		summarizeSteps,
		turnWork,
		type TurnPart
	} from './conversation-turns';

	interface Props {
		part: TurnPart;
		/** How long the part took, already worded */
		took: string | null;
		start: string;
		/** Still being worked on: the line keeps its place before there is anything to say */
		unfinished: boolean;
		open: boolean;
		/** Opened while unfinished: the body is a box of one height, so new steps move nothing */
		boxed: boolean;
		onToggle: () => void;
		onOpen: (id: string) => void;
		agentHref: (agentId: string) => string | null;
	}

	let { part, took, start, unfinished, open, boxed, onToggle, onOpen, agentHref }: Props =
		$props();

	const work = $derived(turnWork([part]));
	// A fold opened on a running turn keeps what stands above its steps as it was then, so no
	// step moves; the closed line stays current, and opening again reads it anew
	const fixed = $derived(open && boxed);
	const lists = () => ({ ...work, tools: summarizeSteps(work.all).tools });
	// Once the line has held its place it stays, so a finished turn moves nothing
	let held = false;
	const slot = $derived((held ||= unfinished));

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

{#if work.all.length}
	<div class="did">
		<button type="button" class="line" aria-expanded={open} onclick={onToggle}>
			<ChevronRight size={14} class="shrink-0 {open ? 'rotate-90' : ''}" aria-hidden="true" />
			{#if work.files.length}
				<b>{plural(work.files.length, 'file')} changed</b>
			{/if}
			{#if work.failedCommands.length}
				<span class="failed">{plural(work.failedCommands.length, 'command')} failed</span>
			{/if}
			{#if work.otherErrors > 0}
				<span class="failed">{plural(work.otherErrors, 'other error')}</span>
			{/if}
			{#if work.subagents.length}
				<span>{plural(work.subagents.length, 'subagent')}</span>
			{/if}
			<span>{plural(work.all.length, 'step')}{took ? `, ${took}` : ''}</span>
		</button>
		{#if open}
			{@const above = fixed ? untrack(lists) : lists()}
			<div class="body" class:boxed>
				{#if above.files.length}
					<h3>Changed {plural(above.files.length, 'file')}</h3>
					<ul>
						{#each above.files as file (file.path)}
							<li class="mono" title={file.path}>
								{file.label}{file.count > 1 ? ` ×${file.count}` : ''}
							</li>
						{/each}
					</ul>
				{:else if above.subagents.length}
					<p class="note">No file edits by Claude itself</p>
				{/if}

				{#if above.failedCommands.length}
					<h3 class="failed">{plural(above.failedCommands.length, 'command')} failed</h3>
					<ul>
						{#each above.failedCommands as call (call.id)}
							<li>
								<button
									type="button"
									class="item mono"
									onclick={() => onOpen(call.id)}
								>
									{call.summary || getDisplayTitle(call)}
								</button>
							</li>
						{/each}
					</ul>
				{/if}
				{#if above.otherErrors > 0}
					<h3 class="failed">{plural(above.otherErrors, 'other error')}</h3>
				{/if}

				{#if above.subagents.length}
					<h3>{plural(above.subagents.length, 'subagent')}</h3>
					<ul>
						{#each above.subagents as spawn (spawn.id)}
							{@const id = spawn.metadata?.spawned_agent_id}
							{@const href = id ? agentHref(id) : null}
							{@const name =
								spawn.summary || spawn.metadata?.subagent_type || 'Subagent'}
							<li>
								{#if href}
									<a class="item" {href}>{name}</a>
								{:else}
									<button
										type="button"
										class="item"
										onclick={() => onOpen(spawn.id)}
									>
										{name}
									</button>
								{/if}
							</li>
						{/each}
					</ul>
				{/if}

				<p class="tools">{above.tools.map((t) => `${t.name} ×${t.count}`).join(' · ')}</p>
				<ol class="steps">
					{#each work.all as step, i (step.id)}
						{@const when = `${formatDate(step.timestamp)} (${formatOffset(step.timestamp, start)})`}
						{#if part.answer && !isEmptyReply(part.answer) && i === part.steps.length}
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
			</div>
		{/if}
	</div>
{:else if slot}
	<div class="did"><p class="line">{unfinished ? 'No steps yet' : 'No steps'}</p></div>
{/if}

<style>
	.did {
		margin: 12px 0 10px;
		font-size: 13px;
		color: var(--text-muted);
		overflow-wrap: anywhere;
	}

	.line {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 2px 12px;
		min-height: 28px;
		text-align: left;
	}

	button.line {
		cursor: pointer;
	}

	button.line:hover {
		color: var(--text-primary);
	}

	b {
		font-weight: 500;
		color: var(--text-primary);
	}

	.body {
		margin: 6px 0 4px 6px;
		padding-left: 16px;
		border-left: 1px solid var(--border);
		color: var(--text-secondary);
	}

	.boxed {
		height: 20rem;
		overflow-y: auto;
		overscroll-behavior: contain;
	}

	h3 {
		margin-top: 10px;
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

	.tools {
		margin: 8px 0 4px;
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
		.did,
		.mono,
		.tools,
		.step,
		.after {
			font-size: 14px;
		}

		.line,
		.item,
		.step {
			min-height: 44px;
		}
	}
</style>
