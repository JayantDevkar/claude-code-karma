<script lang="ts">
	import type { TaskProof } from '$lib/api-types';
	import { proofLine } from '$lib/utils/works-chain';
	import { ago, repoHref, workHref, type NeedItem } from '$lib/utils/works-view';
	import ClampText from './ClampText.svelte';
	import CopyLine from './CopyLine.svelte';

	interface Props {
		items: NeedItem[];
		scopeLabel: string;
		now: number;
		/** False when local-agent did not say which steps are next */
		nextKnown?: boolean;
		/** Keys of the Works whose next steps local-agent did not give */
		unknownFor?: string[];
		/** Full text with the command and draft; collapsed, each item is a link */
		expanded?: boolean;
		/** The path of the page this list is on */
		here?: string;
	}

	let {
		items,
		scopeLabel,
		now,
		nextKnown = true,
		unknownFor = [],
		expanded = false,
		here
	}: Props = $props();

	const NOT_SAID = 'local-agent did not say which steps are next';

	const unknownNote = $derived.by(() => {
		if (!unknownFor.length) return '';
		const names =
			unknownFor.length < 3
				? unknownFor.join(' and ')
				: `${unknownFor.slice(0, -1).join(', ')} and ${unknownFor[unknownFor.length - 1]}`;
		return `${NOT_SAID} for ${names}, so ${unknownFor.length === 1 ? 'its' : 'their'} steps are not listed here.`;
	});

	const nextNote = $derived(
		nextKnown
			? ''
			: `${NOT_SAID}, so ${items.length ? 'some steps may be missing from this list' : 'nothing is listed here'}.`
	);

	const fromReplies = $derived(items.some((item) => item.from === 'reply'));

	const within = (path: string) => !!here && (here === path || here.startsWith(`${path}/`));

	/** Only a hand-back line has proofs: they are the commits it names that were found */
	function proofsOf(item: NeedItem): TaskProof[] {
		const task = item.task;
		return task && item.text === task.ready_for_you ? task.proofs : [];
	}

	/** "ENG-100 · infra · ENG-104 · 3 h ago", without what is empty or what this page already names */
	function where(item: NeedItem): string {
		const { work, repo, ticket } = item;
		return [
			within(workHref(work)) ? '' : work.key,
			repo && within(repoHref(work, repo)) ? '' : repo,
			ticket && here === repoHref(work, repo, ticket) ? '' : ticket,
			ago(item.at, now) || 'age unknown'
		]
			.filter(Boolean)
			.join(' · ');
	}
</script>

{#snippet head(item: NeedItem)}
	<span data-need-head class="flex flex-wrap items-center gap-x-2.5 gap-y-1">
		<span
			data-need-word
			class="inline-flex min-h-6 items-center rounded-full border border-[var(--accent)]/40 bg-[var(--accent-subtle)] px-2.5 text-xs font-semibold text-[var(--accent)]"
			>{item.word}</span
		>
		<span data-need-where class="text-xs text-[var(--text-muted)] [overflow-wrap:anywhere]"
			>{where(item)}</span
		>
	</span>
{/snippet}

{#snippet found(item: NeedItem)}
	{@const proofs = proofsOf(item)}
	{#if proofs.length}
		<div class="space-y-0.5">
			{#each proofs as proof, i (i)}
				<p data-proof class="text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]">
					{proofLine(proof)}
				</p>
			{/each}
		</div>
	{/if}
{/snippet}

{#if items.length || nextNote || unknownNote}
	<section
		aria-label="Needs you"
		class="rounded-lg border border-[var(--accent)]/40 bg-[var(--accent-muted)] p-3 sm:p-4"
	>
		<h2 class="text-base font-semibold text-[var(--text-primary)]">Needs you</h2>
		{#if items.length}
			<p class="mt-0.5 text-xs text-[var(--text-secondary)]">
				{items.length} in {scopeLabel}, oldest first
			</p>
			{#if fromReplies}
				<p class="mt-0.5 text-xs text-[var(--text-muted)]">
					Handed back and Left to you come from agents' replies. They stay listed until
					steps are recorded.
				</p>
			{/if}
			<ul class="mt-3 space-y-2">
				{#each items as item, i (i)}
					<li class="rounded-md border border-[var(--border)] bg-[var(--bg-base)]">
						{#if expanded}
							<div class="space-y-2 px-3 py-2.5">
								{@render head(item)}
								<div>
									<ClampText
										data-need-text
										text={item.text}
										lines={6}
										class="text-sm text-[var(--text-primary)]"
									/>
								</div>
								{@render found(item)}
								{#if item.step?.command}
									<div class="space-y-1">
										<p class="text-xs text-[var(--text-secondary)]">
											Run this yourself
										</p>
										<CopyLine text={item.step.command} label="command" />
									</div>
								{/if}
								{#if item.step?.recipient || item.step?.draft}
									<div class="space-y-1">
										{#if item.step.recipient}
											<p
												data-need-recipient
												class="text-xs text-[var(--text-secondary)]"
											>
												For {item.step.recipient}
											</p>
										{/if}
										{#if item.step.draft}
											<CopyLine text={item.step.draft} label="draft" />
										{/if}
									</div>
								{/if}
								{#if item.href !== here}
									<a
										data-need-open
										href={item.href}
										class="inline-flex min-h-11 items-center text-sm font-medium text-[var(--text-primary)] underline underline-offset-2 [overflow-wrap:anywhere]"
									>
										Open {item.ticket || item.repo || item.work.key}
									</a>
								{/if}
							</div>
						{:else}
							<a
								href={item.href}
								class="flex min-h-11 flex-col gap-1.5 rounded-md px-3 py-2.5 hover:bg-[var(--accent-subtle)]"
							>
								{@render head(item)}
								<span
									data-need-text
									class="line-clamp-2 text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]"
									>{item.text}</span
								>
								{@render found(item)}
							</a>
						{/if}
					</li>
				{/each}
			</ul>
		{/if}
		{#each [nextNote, unknownNote].filter(Boolean) as note (note)}
			<p class="mt-3 text-xs text-[var(--warning)]">{note}</p>
		{/each}
	</section>
{/if}
