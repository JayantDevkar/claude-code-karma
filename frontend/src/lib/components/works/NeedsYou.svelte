<script lang="ts">
	import { ago, type NeedItem } from '$lib/utils/works-view';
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
	}

	let {
		items,
		scopeLabel,
		now,
		nextKnown = true,
		unknownFor = [],
		expanded = false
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

	const where = (item: NeedItem) =>
		(expanded
			? [item.work.key, item.step?.repo, item.step?.ticket]
			: [item.work.key, item.repo]
		)
			.filter(Boolean)
			.join(' · ');
</script>

{#snippet summary(item: NeedItem)}
	<span
		data-need-word
		class="inline-flex min-h-6 items-center rounded-full border border-[var(--accent)]/40 bg-[var(--accent-subtle)] px-2.5 text-xs font-semibold text-[var(--accent)]"
		>{item.word}</span
	>
	<span
		data-need-text
		class="min-w-0 flex-1 basis-56 text-sm text-[var(--text-primary)] [overflow-wrap:anywhere] {expanded
			? 'whitespace-pre-line'
			: 'line-clamp-2'}">{item.text}</span
	>
	<span data-need-where class="text-xs text-[var(--text-muted)] [overflow-wrap:anywhere]"
		>{where(item)} · {ago(item.at, now) || 'age unknown'}</span
	>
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
			<ul class="mt-3 space-y-2">
				{#each items as item, i (i)}
					<li class="rounded-md border border-[var(--border)] bg-[var(--bg-base)]">
						{#if expanded}
							<div class="space-y-2 px-3 py-2.5">
								<div class="flex flex-wrap items-baseline gap-x-3 gap-y-1.5">
									{@render summary(item)}
								</div>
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
							</div>
						{:else}
							<a
								href={item.href}
								class="flex min-h-11 flex-wrap items-baseline gap-x-3 gap-y-1.5 rounded-md px-3 py-2.5 hover:bg-[var(--accent-subtle)]"
							>
								{@render summary(item)}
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
