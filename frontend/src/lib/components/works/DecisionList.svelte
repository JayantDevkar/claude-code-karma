<script lang="ts">
	import type { WorkDecision } from '$lib/api-types';
	import { ago } from '$lib/utils/works-view';

	interface Props {
		decisions: WorkDecision[];
		/** Every decision of the Work, to find the one that replaces a listed one */
		all: WorkDecision[];
		now: number;
	}

	let { decisions, all, now }: Props = $props();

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
	const rows = $derived(
		[...decisions]
			.sort((a, b) => {
				const [x, y] = [timeOf(a.at), timeOf(b.at)];
				return x === y ? 0 : x > y ? -1 : 1;
			})
			.map((d) => ({ d, newer: all.find((n) => n.replaces === d.id && n.id !== d.id) }))
	);
</script>

<ul class="divide-y divide-[var(--border)]">
	{#each rows as { d, newer } (d.id)}
		<li data-decision={d.id} class="space-y-1 py-2.5">
			{#if d.question}
				<p class="text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]">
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
				{#if d.derived}
					<span
						class="rounded-full border border-[var(--border)] bg-[var(--bg-muted)] px-1.5 text-[11px] text-[var(--text-secondary)]"
						>read from the transcript</span
					>
				{/if}
			</p>
		</li>
	{/each}
</ul>
