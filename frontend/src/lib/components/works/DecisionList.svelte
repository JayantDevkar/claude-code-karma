<script lang="ts">
	import { ChevronDown } from 'lucide-svelte';
	import type { WorkDecision } from '$lib/api-types';
	import { ago } from '$lib/utils/works-view';

	interface Props {
		decisions: WorkDecision[];
		/** Every decision of the Work, to find the one that replaces a listed one */
		all: WorkDecision[];
		now: number;
		/** How many decisions show before the rest are folded away */
		limit?: number;
	}

	let { decisions, all, now, limit = 8 }: Props = $props();

	let showAll = $state(false);
	let showRules = $state(false);

	const KINDS: Record<string, string> = {
		choice: 'Choice',
		approval: 'Approval',
		dev_action: 'Dev action',
		rule: 'Rule',
		agreement: 'Agreement',
		design_call: 'Design call'
	};

	const timeOf = (iso: string) => {
		const t = iso ? Date.parse(iso) : NaN;
		return Number.isNaN(t) ? -Infinity : t;
	};

	function who(d: WorkDecision): string {
		if (d.who === 'user') return 'you';
		if (d.who === 'peer') return d.repo ? `${d.repo} agent` : 'agent';
		return d.who;
	}

	/** Newest first; a decision with no readable time goes last */
	const rowsOf = (list: WorkDecision[]) =>
		[...list]
			.sort((a, b) => {
				const [x, y] = [timeOf(a.at), timeOf(b.at)];
				return x === y ? 0 : x > y ? -1 : 1;
			})
			.map((d) => ({ d, newer: all.find((n) => n.replaces === d.id && n.id !== d.id) }));

	/** Said once above the rows instead of on each */
	const allDerived = $derived(decisions.length > 0 && decisions.every((d) => d.derived));
	const main = $derived(rowsOf(decisions.filter((d) => d.kind !== 'rule')));
	const rules = $derived(rowsOf(decisions.filter((d) => d.kind === 'rule')));
	const rows = $derived(showAll ? main : main.slice(0, limit));
</script>

{#snippet list(items: typeof main)}
	<ul class="divide-y divide-[var(--border)]">
		{#each items as { d, newer } (d.id)}
			<li data-decision={d.id} class="space-y-1 py-2.5">
				{#if d.question}
					<p
						data-decision-question
						title={d.question}
						class="line-clamp-2 text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]"
					>
						{d.question}
					</p>
				{/if}
				<p
					class="text-sm [overflow-wrap:anywhere] whitespace-pre-line {newer
						? 'text-[var(--text-muted)] line-through'
						: 'text-[var(--text-primary)]'}"
				>
					{d.text}
				</p>
				{#if newer}
					<p class="text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]">
						replaced by <span class="text-[var(--text-primary)]">{newer.text}</span>
					</p>
				{/if}
				<p
					class="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-xs text-[var(--text-muted)] [overflow-wrap:anywhere]"
				>
					<span>{KINDS[d.kind] ?? (d.raw_kind || 'Other')}</span>
					{#each [who(d), d.ticket, ago(d.at, now) || 'age unknown'].filter(Boolean) as part, i (i)}
						<span aria-hidden="true">·</span>
						<span>{part}</span>
					{/each}
					{#if d.files.length}
						<span aria-hidden="true">·</span>
						<span class="font-mono">{d.files.join(', ')}</span>
					{/if}
					{#if d.derived && !allDerived}
						<span
							data-decision-derived
							class="rounded-full border border-[var(--border)] bg-[var(--bg-muted)] px-1.5 text-[11px] text-[var(--text-secondary)]"
							>read from the transcript</span
						>
					{/if}
				</p>
			</li>
		{/each}
	</ul>
{/snippet}

{#snippet fold(label: string, open: boolean, toggle: () => void)}
	<button
		type="button"
		aria-expanded={open}
		onclick={toggle}
		class="inline-flex min-h-11 items-center gap-1.5 rounded-md px-1 text-sm text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
	>
		<ChevronDown size={14} aria-hidden="true" class={open ? 'rotate-180' : ''} />
		{label}
	</button>
{/snippet}

{#if allDerived}
	<p class="text-xs text-[var(--text-muted)]">All read from the transcripts</p>
{/if}
{#if rows.length}
	{@render list(rows)}
{/if}
{#if main.length > limit}
	{@render fold(`Show all ${main.length} decisions`, showAll, () => (showAll = !showAll))}
{/if}
{#if rules.length}
	<div class={main.length ? 'mt-1 border-t border-[var(--border)]' : ''}>
		{@render fold(
			`${rules.length} ${rules.length === 1 ? 'rule' : 'rules'} given to agents`,
			showRules,
			() => (showRules = !showRules)
		)}
		{#if showRules}
			{@render list(rules)}
		{/if}
	</div>
{/if}
