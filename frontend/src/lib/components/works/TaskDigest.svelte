<script lang="ts">
	import { untrack } from 'svelte';
	import type { Work, WorkTask } from '$lib/api-types';
	import { API_BASE } from '$lib/config';
	import { exchangeTime } from '$lib/utils/works';
	import { proofLines } from '$lib/utils/works-chain';
	import { age, ago } from '$lib/utils/works-view';
	import ClampText from './ClampText.svelte';

	interface Props {
		task: WorkTask;
		/** The Work the task belongs to, which credits its proofs */
		work: Work;
		now: number;
	}

	let { task, work, now }: Props = $props();

	const workKey = $derived(work.key);

	interface RawText {
		/** The Work, task and reply time the text was asked for, so it is never shown for another */
		ref: string;
		status: 'loading' | 'ready' | 'failed';
		request: string;
		reply: string;
	}

	const LABEL = 'text-xs font-medium text-[var(--text-muted)]';
	const VALUE = 'text-sm text-[var(--text-primary)] whitespace-pre-line [overflow-wrap:anywhere]';
	const TEXT = 'text-sm text-[var(--text-primary)]';

	let open = $state(false);
	let fetched = $state<RawText | null>(null);

	// The reply time is in the key, so a reply that arrives later is asked for again
	const ref = $derived(`${workKey}/${task.id}/${task.answered_at}`);
	const raw = $derived(fetched?.ref === ref ? fetched : null);

	async function load(forRef: string, key: string, id: string) {
		fetched = { ref: forRef, status: 'loading', request: '', reply: '' };
		let next: RawText = { ref: forRef, status: 'failed', request: '', reply: '' };
		try {
			const res = await fetch(
				`${API_BASE}/works/${encodeURIComponent(key)}/tasks/${encodeURIComponent(id)}`
			);
			if (!res.ok) throw new Error(`HTTP ${res.status}`);
			const body = await res.json();
			next = {
				ref: forRef,
				status: 'ready',
				request: typeof body.request === 'string' ? body.request : '',
				reply: typeof body.reply === 'string' ? body.reply : ''
			};
		} catch {
			// next stays failed
		}
		if (fetched?.ref === forRef) fetched = next;
	}

	$effect(() => {
		if (open) {
			if (!raw) untrack(() => void load(ref, workKey, task.id));
		} else if (fetched?.status === 'failed') {
			// Closing clears a failure, so opening again tries again
			fetched = null;
		}
	});

	const duration = $derived.by(() => {
		const end = Date.parse(task.answered_at);
		if (Number.isNaN(end)) return '';
		const taken = age(task.asked_at, end);
		return taken === 'just now' ? 'under a minute' : taken;
	});

	const proofs = $derived(proofLines(work, task.proofs));
	const answered = $derived(!!task.answered_at || !!task.outcome);
	const askedAgo = $derived(ago(task.asked_at, now) || 'age unknown');

	const evidence = $derived(
		(
			[
				['Committed', task.committed],
				['Tests', task.tests],
				['Changed', task.changed]
			] as const
		).filter(([, value]) => value.trim() !== '')
	);
	const extra = $derived(task.extra.filter((part) => part.text.trim() !== ''));
	const hasRows = $derived(
		!!(
			task.goal ||
			task.need ||
			task.outcome ||
			evidence.length ||
			task.not_verified ||
			task.ready_for_you ||
			proofs.length ||
			extra.length ||
			task.open.length ||
			task.grounding
		)
	);
</script>

{#snippet field(label: string, text: string)}
	<div>
		<dt class={LABEL}>{label}</dt>
		<dd><ClampText {text} class={TEXT} /></dd>
	</div>
{/snippet}

{#snippet rawText(label: string, text: string)}
	<div class="space-y-1">
		<p class={LABEL}>{label}</p>
		{#if text}
			<pre
				class="font-mono text-xs whitespace-pre-wrap text-[var(--text-primary)] [overflow-wrap:anywhere]">{text}</pre>
		{:else}
			<p class="text-xs text-[var(--text-muted)]">Not recorded</p>
		{/if}
	</div>
{/snippet}

<article
	data-task={task.id}
	class="space-y-2 rounded-md border border-[var(--border)] bg-[var(--bg-base)] p-3"
>
	<div class="space-y-0.5">
		<div class="flex flex-wrap items-baseline gap-x-2 gap-y-1">
			<h3 class="text-sm font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]">
				{task.title || 'Untitled task'}
			</h3>
			{#if task.tag}
				<span
					class="rounded border border-[var(--border)] px-1.5 font-mono text-[11px] text-[var(--text-secondary)]"
					>{task.tag}</span
				>
			{/if}
		</div>
		<p class="text-xs text-[var(--text-muted)] [overflow-wrap:anywhere]">
			asked{task.asked_by ? ` by ${task.asked_by}` : ''}
			<time
				datetime={task.asked_at || undefined}
				title={exchangeTime(task.asked_at) || undefined}>{askedAgo}</time
			>
			· {#if answered}answered{duration ? ` in ${duration}` : ''}{:else}No reply yet{/if}
		</p>
	</div>

	{#if hasRows}
		<dl class="space-y-2">
			{#if task.goal}
				{@render field('Why', task.goal)}
			{/if}
			{#if task.need}
				{@render field('Asked for', task.need)}
			{/if}
			{#if task.outcome}
				{@render field('Outcome', task.outcome)}
			{/if}
			{#if evidence.length}
				<div>
					<dt class={LABEL}>Evidence</dt>
					<dd class="space-y-0.5">
						{#each evidence as [label, value] (label)}
							<div class="flex items-baseline gap-1.5">
								<span class="shrink-0 text-sm text-[var(--text-muted)]"
									>{label}</span
								>
								<div class="min-w-0 flex-1">
									<ClampText text={value} class={TEXT} />
								</div>
							</div>
						{/each}
					</dd>
				</div>
			{/if}
			{#if task.not_verified}
				{@render field('Not verified', task.not_verified)}
			{/if}
			{#if task.ready_for_you || proofs.length}
				<div>
					<dt class={LABEL}>Handed back to you</dt>
					<dd class="space-y-1">
						{#if task.ready_for_you}
							<ClampText text={task.ready_for_you} class={TEXT} />
						{/if}
						{#each proofs as line, i (i)}
							<p
								data-proof
								class="text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]"
							>
								{line}
							</p>
						{/each}
					</dd>
				</div>
			{/if}
			{#each extra as part, i (i)}
				{@render field(part.label || 'Other', part.text)}
			{/each}
			{#if task.open.length}
				<div>
					<dt class={LABEL}>Left for you to decide</dt>
					<dd>
						<ul class="list-disc space-y-0.5 pl-4">
							{#each task.open as line, i (i)}
								<li class={VALUE}>{line}</li>
							{/each}
						</ul>
					</dd>
				</div>
			{/if}
			{#if task.grounding}
				<div>
					<dt class={LABEL}>Grounding</dt>
					<dd
						class="font-mono text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]"
					>
						{task.grounding}
					</dd>
				</div>
			{/if}
		</dl>
	{/if}

	{#if task.session_ref && task.session}
		<a
			data-task-session
			href="/s/{encodeURIComponent(task.session)}"
			class="inline-flex min-h-11 items-center text-sm font-medium text-[var(--text-primary)] underline underline-offset-2"
			>Open the session that answered</a
		>
	{/if}

	{#if task.has_text}
		<details bind:open class="rounded-md border border-[var(--border)]">
			<summary
				class="flex min-h-11 cursor-pointer items-center px-3 text-sm font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
				>Read the full request and reply</summary
			>
			{#if open}
				<div class="space-y-3 border-t border-[var(--border)] px-3 py-3">
					{#if !raw || raw.status === 'loading'}
						<p role="status" class="text-xs text-[var(--text-muted)]">
							Loading the text
						</p>
					{:else if raw.status === 'failed'}
						<p role="status" class="text-xs text-[var(--warning)]">
							Could not load the text
						</p>
					{:else}
						{@render rawText('Request', raw.request)}
						{@render rawText('Reply', raw.reply)}
						{#if task.cut}
							<p class="text-xs text-[var(--text-muted)]">
								(cut at 8,000 characters)
							</p>
						{/if}
					{/if}
				</div>
			{/if}
		</details>
	{/if}
</article>
