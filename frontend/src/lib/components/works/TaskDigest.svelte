<script lang="ts">
	import { untrack } from 'svelte';
	import type { Work, WorkTask } from '$lib/api-types';
	import { API_BASE } from '$lib/config';
	import { exchangeTime } from '$lib/utils/works';
	import { proofLines } from '$lib/utils/works-chain';
	import { age, ago } from '$lib/utils/works-view';
	import { AlertTriangle, ArrowRight, Check, CircleHelp } from 'lucide-svelte';
	import { repoHref } from '$lib/utils/works-view';
	import ClampText from './ClampText.svelte';

	interface Props {
		task: WorkTask;
		/** The Work the task belongs to, which credits its proofs */
		work: Work;
		now: number;
		/** Name the task's ticket; off where the ticket is the page itself */
		showTicket?: boolean;
	}

	let { task, work, now, showTicket = false }: Props = $props();

	const workKey = $derived(work.key);

	interface RawText {
		/** The Work, task and reply time the text was asked for, so it is never shown for another */
		ref: string;
		status: 'loading' | 'ready' | 'failed';
		request: string;
		reply: string;
	}

	const LABEL = 'text-[13px] text-[var(--text-secondary)]';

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

	/** What the reply proves, and what it says it did not check */
	const proof = $derived(
		[
			task.tests.trim() ? { ok: true, label: 'Tests', text: task.tests } : null,
			task.committed.trim() ? { ok: true, label: 'Committed', text: task.committed } : null,
			task.not_verified.trim()
				? { ok: false, label: 'Not checked', text: task.not_verified }
				: null
		].filter((p): p is { ok: boolean; label: string; text: string } => p !== null)
	);
	const forYou = $derived(!!task.ready_for_you.trim() || task.open.length > 0);
	const extra = $derived(task.extra.filter((part) => part.text.trim() !== ''));
	/** The rest of the reply, kept behind "Details" */
	const details = $derived(
		(
			[
				['Why', task.goal],
				['Asked for', answered ? task.need : ''],
				['Changed', task.changed],
				...extra.map((part) => [part.label || 'Other', part.text] as const)
			] as const
		).filter(([, text]) => text.trim() !== '')
	);
	const hasDetails = $derived(
		details.length > 0 ||
			proofs.length > 0 ||
			!!task.grounding ||
			task.has_text ||
			!!(task.session_ref && task.session)
	);
	/** Before a reply, the request is the body */
	const body = $derived(answered ? task.outcome : task.need || task.goal);
</script>

{#snippet rawText(label: string, text: string)}
	<div class="space-y-1">
		<p class={LABEL}>{label}</p>
		{#if text}
			<pre
				class="font-mono text-xs whitespace-pre-wrap text-[var(--text-primary)] [overflow-wrap:anywhere]">{text}</pre>
		{:else}
			<p class="text-xs text-[var(--text-secondary)]">Not recorded</p>
		{/if}
	</div>
{/snippet}

<article data-task={task.id} class="space-y-2.5">
	<header class="flex items-start gap-2.5">
		<span
			aria-hidden="true"
			class="mt-1.5 h-2 w-2 shrink-0 rounded-full {answered
				? 'bg-[var(--text-primary)]'
				: 'border-[1.5px] border-[var(--text-secondary)]'}"
		></span>
		<div class="min-w-0 flex-1">
			<h3 class="text-sm font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]">
				{task.title || 'Untitled task'}
			</h3>
			<p class="mt-0.5 flex flex-wrap gap-x-2 text-xs text-[var(--text-secondary)]">
				{#if showTicket && task.ticket}
					<a
						href={repoHref(work, task.repo, task.ticket)}
						class="font-mono hover:text-[var(--text-primary)] hover:underline"
						>{task.ticket}</a
					>
				{/if}
				<span>
					{#if answered}
						Answered{duration ? ` in ${duration}` : ''}
					{:else}
						Sent{task.asked_by ? ` by ${task.asked_by}` : ''}, no reply yet
					{/if}
				</span>
			</p>
		</div>
		<time
			class="shrink-0 text-xs text-[var(--text-secondary)]"
			datetime={task.asked_at || undefined}
			title={exchangeTime(task.asked_at) || undefined}>{askedAgo}</time
		>
	</header>

	<div class="space-y-2.5 pl-[1.125rem]">
		{#if body}
			<ClampText
				text={body}
				lines={3}
				class="text-sm {answered
					? 'text-[var(--text-primary)]'
					: 'text-[var(--text-secondary)]'}"
			/>
		{/if}

		{#if forYou}
			<ul data-for-you class="space-y-1">
				{#if task.ready_for_you.trim()}
					<li class="flex items-start gap-2 text-sm text-[var(--text-primary)]">
						<ArrowRight
							size={14}
							class="mt-0.5 shrink-0 text-[var(--warning)]"
							aria-label="Handed back to you"
						/>
						<span class="min-w-0 [overflow-wrap:anywhere]">{task.ready_for_you}</span>
					</li>
				{/if}
				{#each task.open as line, i (i)}
					<li class="flex items-start gap-2 text-sm text-[var(--text-primary)]">
						<CircleHelp
							size={14}
							class="mt-0.5 shrink-0 text-[var(--warning)]"
							aria-label="Left for you to decide"
						/>
						<span class="min-w-0 [overflow-wrap:anywhere]">{line}</span>
					</li>
				{/each}
			</ul>
		{/if}

		{#if proof.length}
			<ul data-proof-list class="space-y-0.5 text-xs">
				{#each proof as p (p.label)}
					<li class="flex items-start gap-1.5">
						{#if p.ok}
							<Check
								size={13}
								class="mt-px shrink-0 text-[var(--text-primary)]"
								aria-hidden="true"
							/>
						{:else}
							<AlertTriangle
								size={13}
								class="mt-px shrink-0 text-[var(--warning)]"
								aria-hidden="true"
							/>
						{/if}
						<span class="min-w-0 [overflow-wrap:anywhere]">
							<span class="text-[var(--text-secondary)]">{p.label}</span>
							<span class="text-[var(--text-primary)]">{p.text}</span>
						</span>
					</li>
				{/each}
			</ul>
		{/if}

		{#if hasDetails}
			<details bind:open class="group">
				<summary
					class="inline-flex min-h-8 cursor-pointer list-none items-center gap-1 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] [&::-webkit-details-marker]:hidden"
				>
					<span class="transition-transform group-open:rotate-90" aria-hidden="true"
						>›</span
					>
					{open ? 'Hide details' : 'Details'}
				</summary>
				<div class="mt-2 space-y-3">
					{#if details.length}
						<dl class="space-y-2">
							{#each details as [label, text] (label)}
								<div>
									<dt class={LABEL}>{label}</dt>
									<dd>
										<ClampText
											{text}
											class="text-sm text-[var(--text-primary)]"
										/>
									</dd>
								</div>
							{/each}
						</dl>
					{/if}
					{#each proofs as line, i (i)}
						<p
							data-proof
							class="text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]"
						>
							{line}
						</p>
					{/each}
					{#if task.grounding}
						<p
							class="font-mono text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]"
						>
							{task.grounding}
						</p>
					{/if}
					{#if task.session_ref && task.session}
						<a
							data-task-session
							href="/s/{encodeURIComponent(task.session)}"
							class="inline-flex min-h-9 items-center text-sm font-medium text-[var(--text-primary)] underline underline-offset-2"
							>Open the session that answered</a
						>
					{/if}
					{#if task.has_text}
						{#if !raw || raw.status === 'loading'}
							<p role="status" class="text-xs text-[var(--text-secondary)]">
								Loading the full request and reply
							</p>
						{:else if raw.status === 'failed'}
							<p role="status" class="text-xs text-[var(--warning)]">
								Could not load the full request and reply
							</p>
						{:else}
							{@render rawText('Full request', raw.request)}
							{@render rawText('Full reply', raw.reply)}
							{#if task.cut}
								<p class="text-xs text-[var(--text-secondary)]">
									(cut at 8,000 characters)
								</p>
							{/if}
						{/if}
					{/if}
				</div>
			</details>
		{/if}
	</div>
</article>
