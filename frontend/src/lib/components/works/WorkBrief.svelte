<script lang="ts">
	import type { Work } from '$lib/api-types';
	import { ago, checks, stepStatus } from '$lib/utils/works-view';
	import StateChip from './StateChip.svelte';

	interface Props {
		work: Work;
		now: number;
	}

	let { work, now }: Props = $props();

	const brief = $derived(work.brief);
	const written = $derived(brief ? ago(brief.at, now) : '');
	const done = $derived(checks(work).map((step) => ({ step, status: stepStatus(step) })));
</script>

<section aria-labelledby="work-brief-heading" class="space-y-4">
	<h2 id="work-brief-heading" class="sr-only">Before, after and done when</h2>
	{#if brief}
		<div>
			<div class="grid gap-3 min-[900px]:grid-cols-2">
				{#each [{ label: 'Before', text: brief.before }, { label: 'After', text: brief.after }] as side (side.label)}
					<div
						class="rounded-lg border border-[var(--border)] p-3 {side.label === 'After'
							? 'bg-[var(--bg-base)]'
							: 'bg-[var(--bg-subtle)]'}"
					>
						<h3
							class="text-xs font-semibold tracking-wide text-[var(--text-muted)] uppercase"
						>
							{side.label}
						</h3>
						<p
							class="mt-1 text-sm whitespace-pre-line text-[var(--text-primary)] [overflow-wrap:anywhere]"
						>
							{side.text || 'Not recorded'}
						</p>
					</div>
				{/each}
			</div>
			<p class="mt-1.5 text-xs text-[var(--text-muted)]">
				Written {written || 'at an unknown time'}
			</p>
		</div>
	{:else}
		<p class="text-sm text-[var(--text-muted)]">No brief recorded yet</p>
	{/if}

	<div>
		<h3 class="text-xs font-semibold tracking-wide text-[var(--text-muted)] uppercase">
			Done when
		</h3>
		{#if done.length}
			<ul class="mt-2 grid gap-3 min-[900px]:grid-cols-[repeat(auto-fill,minmax(13rem,1fr))]">
				{#each done as { step, status } (step.id)}
					<li
						data-check={step.id}
						class="space-y-1.5 rounded-lg border p-3 {status.tone === 'open'
							? 'border-dashed border-[var(--warning)]/50'
							: 'border-[var(--border)]'}"
					>
						<StateChip tone={status.tone} label={status.label} />
						<p class="text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]">
							{step.text}
						</p>
						{#if step.evidence.trim()}
							<p
								class="text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]"
							>
								<span class="text-[var(--text-muted)]">Evidence</span>
								<span>{step.evidence}</span>
							</p>
						{/if}
						<p class="text-xs text-[var(--text-muted)]">
							{ago(step.at, now) || 'age unknown'}
						</p>
					</li>
				{/each}
			</ul>
		{:else}
			<p class="mt-1 text-sm text-[var(--text-muted)]">No done-when checks recorded yet</p>
		{/if}
	</div>
</section>
