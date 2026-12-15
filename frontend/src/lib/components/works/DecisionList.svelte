<script lang="ts">
	import {
		ArrowRightLeft,
		BadgeCheck,
		ChevronDown,
		Circle,
		Handshake,
		PenTool,
		Scale,
		Split,
		Wrench
	} from 'lucide-svelte';
	import type { WorkDecision } from '$lib/api-types';
	import { ago } from '$lib/utils/works-view';
	import ClampText from './ClampText.svelte';

	interface Props {
		decisions: WorkDecision[];
		/** Every decision of the Work, to find the one that replaces a listed one */
		all: WorkDecision[];
		now: number;
		/** How many decisions show before the rest are folded away */
		limit?: number;
		/** Links a decision's ticket; without it the ticket is named as text */
		ticketHref?: (key: string) => string;
		/** Hide the ticket where the page is that ticket */
		hideTicket?: boolean;
	}

	let { decisions, all, now, limit = 8, ticketHref, hideTicket = false }: Props = $props();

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

	/** One small mark per kind, so a column of them can be scanned */
	const ICONS: Record<string, typeof Circle> = {
		choice: Split,
		approval: BadgeCheck,
		dev_action: Wrench,
		rule: Scale,
		agreement: Handshake,
		design_call: PenTool,
		handoff: ArrowRightLeft
	};

	/** Decisions are written in Markdown; show the words, not the ** and __ marks */
	const plain = (text: string) => text.replace(/\*\*|__/g, '').replace(/^#+\s+/gm, '');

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
			{@const Icon = ICONS[d.kind] ?? Circle}
			{@const kind = KINDS[d.kind] ?? (d.raw_kind || 'Other')}
			<li data-decision={d.id} class="flex gap-2.5 py-3">
				<Icon
					size={14}
					class="mt-0.5 shrink-0 text-[var(--text-secondary)]"
					aria-hidden="true"
				/>
				<div class="min-w-0 flex-1 space-y-1">
					{#if d.question}
						<p
							data-decision-question
							title={d.question}
							class="line-clamp-2 text-[13px] text-[var(--text-secondary)] [overflow-wrap:anywhere]"
						>
							{d.question}
						</p>
					{/if}
					<ClampText
						text={plain(d.text)}
						lines={3}
						class="text-sm {newer
							? 'text-[var(--text-secondary)] line-through'
							: 'text-[var(--text-primary)]'}"
					/>
					{#if newer}
						<p class="text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]">
							Replaced by <span class="text-[var(--text-primary)]">{newer.text}</span>
						</p>
					{/if}
					<p class="text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]">
						{kind}{d.who
							? ` by ${who(d)}`
							: ''}{#if d.ticket && !hideTicket}{' on '}{#if ticketHref}<a
									href={ticketHref(d.ticket)}
									class="font-mono hover:text-[var(--text-primary)] hover:underline"
									>{d.ticket}</a
								>{:else}<span class="font-mono">{d.ticket}</span
								>{/if}{/if}{#if d.derived && !allDerived}<span data-decision-derived
								>, read from a transcript</span
							>{/if}
					</p>
					{#if d.files.length}
						<p
							class="font-mono text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]"
						>
							{d.files.join(', ')}
						</p>
					{/if}
				</div>
				<time
					class="shrink-0 text-xs text-[var(--text-secondary)]"
					datetime={d.at || undefined}>{ago(d.at, now) || ''}</time
				>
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
	<p class="pb-1 text-xs text-[var(--text-secondary)]">
		Nobody wrote these down; they were read from the session transcripts.
	</p>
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
