<script lang="ts">
	import type { TimelineEvent } from '$lib/api-types';
	import TerminalFocusButton from '$lib/components/TerminalFocusButton.svelte';
	import EventContent from './EventContent.svelte';
	import { getDisplayTitle } from './timeline-display';
	import type { WaitingFor } from './conversation-turns';

	interface Props {
		waitingFor: WaitingFor;
		calls: TimelineEvent[];
		/** Set when the session's terminal can be brought to the front */
		terminalSessionId?: string | null;
	}

	let { waitingFor, calls, terminalSessionId = null }: Props = $props();

	const TITLES: Record<WaitingFor, string> = {
		question: 'Claude is waiting for your answer',
		plan: 'Claude is waiting for you to approve a plan',
		permission: 'Claude is waiting for your permission',
		unknown: 'Claude is waiting for you'
	};

	interface Question {
		question: string;
		multiSelect?: boolean;
		options?: { label: string; description?: string }[];
	}

	const input = $derived((calls[0]?.metadata ?? {}) as Record<string, unknown>);
	const questions = $derived(
		waitingFor === 'question' && Array.isArray(input.questions)
			? (input.questions as Question[])
			: []
	);
	// The plan drawn by the same markdown renderer as an answer
	const planEvent = $derived.by<TimelineEvent | null>(() => {
		if (waitingFor !== 'plan' || typeof input.plan !== 'string') return null;
		return { ...calls[0], event_type: 'response', metadata: { full_text: input.plan } };
	});
	let wholePlan = $state(false);
	const longPlan = $derived(String(input.plan ?? '').split('\n').length > 14);

	function detail(call: TimelineEvent): string {
		const command = (call.metadata as Record<string, unknown>)?.command;
		return typeof command === 'string' ? command : (call.summary ?? '');
	}
</script>

{#snippet act()}
	<div class="act">
		{#if terminalSessionId}
			<TerminalFocusButton sessionId={terminalSessionId} variant="answer" />
		{:else}
			<p class="hint">Answer it in the terminal that runs this session.</p>
		{/if}
	</div>
{/snippet}

<section class="waiting-card" aria-label="Waiting on you">
	<h3 class="kicker">{TITLES[waitingFor]}</h3>
	<!-- Above the calls: many can be pending at once, and would push it off the screen -->
	{#if waitingFor === 'permission'}{@render act()}{/if}

	{#if questions.length}
		{#each questions as q, i (i)}
			<p class="question">{q.question}</p>
			{#if q.multiSelect}<p class="hint">You can choose more than one.</p>{/if}
			<ol>
				{#each q.options ?? [] as option, j (j)}
					<li>
						{option.label}
						{#if option.description}<span class="hint">{option.description}</span>{/if}
					</li>
				{/each}
			</ol>
		{/each}
	{:else if planEvent}
		<div class="plan turn-md" class:folded={longPlan && !wholePlan}>
			<EventContent event={planEvent} plain />
		</div>
		{#if longPlan}
			<button type="button" class="more" onclick={() => (wholePlan = !wholePlan)}>
				{wholePlan ? 'Show less' : 'Show the whole plan'}
			</button>
		{/if}
	{:else if waitingFor === 'permission' && calls.length}
		{#if calls.length > 1}<p class="hint">One of these needs your permission.</p>{/if}
		{#each calls as call (call.id)}
			<p class="question">{getDisplayTitle(call)}</p>
			{#if detail(call)}<pre>{detail(call)}</pre>{/if}
		{/each}
	{:else}
		<p class="hint">What it asks is shown in the terminal.</p>
	{/if}

	{#if waitingFor !== 'permission'}{@render act()}{/if}
</section>

<style>
	.waiting-card {
		margin-top: 20px;
		padding: 16px 20px;
		overflow-wrap: anywhere;
		color: var(--text-primary);
		background: var(--info-subtle);
		border: 1px solid color-mix(in srgb, var(--info) 35%, transparent);
		border-radius: var(--radius-lg);
	}

	.kicker {
		font-size: 14px;
		font-weight: 600;
		color: var(--info);
	}

	.question {
		max-width: 68ch;
		margin-top: 8px;
		font-size: 16px;
		font-weight: 600;
		line-height: 1.4;
		white-space: pre-line;
		text-wrap: pretty;
	}

	ol {
		max-width: 68ch;
		margin: 8px 0 0 20px;
		list-style: lower-alpha;
		font-size: 15px;
	}

	li {
		margin-top: 4px;
		padding-left: 4px;
	}

	.hint {
		display: block;
		font-size: 14px;
		color: var(--text-secondary);
	}

	pre {
		max-height: 12rem;
		margin-top: 4px;
		padding: 8px 10px;
		overflow: auto;
		white-space: pre-wrap;
		font-family: var(--font-mono);
		font-size: 13px;
		background: var(--bg-base);
		border: 1px solid var(--border);
		border-radius: var(--radius-md);
	}

	.plan {
		margin-top: 8px;
	}

	/* Muted text is under 4.5:1 on the tint */
	.plan :global(blockquote) {
		color: var(--text-secondary);
	}

	.folded {
		max-height: 16rem;
		overflow: hidden;
		mask-image: linear-gradient(to bottom, #000 75%, transparent);
	}

	.more {
		min-height: 28px;
		font-size: 13px;
		font-weight: 500;
		color: var(--info);
		cursor: pointer;
	}

	.more:hover {
		text-decoration: underline;
	}

	.act {
		margin-top: 12px;
	}

	.act:not(:last-child) {
		margin-bottom: 12px;
	}

	@container turns (max-width: 680px) {
		pre,
		.more {
			font-size: 14px;
		}
	}
</style>
