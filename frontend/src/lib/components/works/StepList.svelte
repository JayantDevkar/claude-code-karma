<script lang="ts">
	import type { WorkStepRec } from '$lib/api-types';
	import { ago, ownerWords, stepStatus, type ViewTone } from '$lib/utils/works-view';
	import StateChip from './StateChip.svelte';

	interface Props {
		steps: WorkStepRec[];
		now: number;
		/** Numbers each row from 1, as the map numbers its hand-offs */
		numbered?: boolean;
		/** A closed Work asks for nothing */
		closed?: boolean;
	}

	let { steps, now, numbered = false, closed = false }: Props = $props();

	function status(step: WorkStepRec): { label: string; tone: ViewTone } {
		const s = stepStatus(step);
		return closed && s.tone === 'needs' ? { label: 'Not done', tone: 'idle' } : s;
	}

	const rows = $derived(steps.map((step) => ({ step, status: status(step) })));
</script>

<ul class="divide-y divide-[var(--border)]">
	{#each rows as { step, status: s }, i (step.id)}
		<li data-step={step.id} class="flex gap-3 py-2.5">
			{#if numbered}
				<span
					data-n
					class="flex h-5 w-5 shrink-0 items-center justify-center rounded-full border text-xs font-bold {s.tone ===
					'open'
						? 'border-dashed border-[var(--warning)] bg-[var(--warning-subtle)] text-[var(--warning)]'
						: 'border-[var(--text-muted)] bg-[var(--bg-muted)] text-[var(--text-secondary)]'}"
				>
					{i + 1}
				</span>
			{/if}
			<div class="min-w-0 flex-1 space-y-1">
				<div class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
					<p
						class="min-w-0 flex-1 basis-48 text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]"
					>
						{#if step.kind === 'handoff' && step.repo && step.to_repo}
							<span class="font-semibold">{step.repo} → {step.to_repo}</span>
							<span aria-hidden="true">·</span>
						{/if}
						<span class="whitespace-pre-line">{step.text}</span>
					</p>
					<StateChip tone={s.tone} label={s.label} />
				</div>
				{#if step.evidence.trim()}
					<p class="text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]">
						<span class="text-[var(--text-muted)]">Evidence</span>
						<span>{step.evidence}</span>
					</p>
				{/if}
				<p class="text-xs text-[var(--text-muted)] [overflow-wrap:anywhere]">
					{ownerWords(step) || 'owner unknown'} · {ago(step.at, now) || 'age unknown'}
				</p>
			</div>
		</li>
	{/each}
</ul>
