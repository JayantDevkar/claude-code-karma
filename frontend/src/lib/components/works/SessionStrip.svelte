<script lang="ts">
	import type { Work, WorkSession } from '$lib/api-types';
	import { sessionLetter } from '$lib/utils/works-chain';
	import SessionMark from './SessionMark.svelte';

	interface Props {
		work: Work;
	}

	let { work }: Props = $props();

	const HOW_WORDS: Record<string, string> = {
		took_lead: 'took the lead',
		commit: 'made a commit'
	};

	const count = (n: number) => `${n} commit${n === 1 ? '' : 's'}`;

	function howWords(s: WorkSession): string {
		if (s.how === 'other') return s.raw_how || 'other';
		return HOW_WORDS[s.how] ?? s.how;
	}

	function detail(s: WorkSession): string {
		return [howWords(s), count(s.commits), s.timing > 0 ? `${s.timing} by timing` : '']
			.filter(Boolean)
			.join(', ');
	}
</script>

{#if work.sessions.length}
	<ul class="flex flex-wrap gap-2">
		{#each work.sessions as s, i (s.id)}
			<li
				data-session={s.id}
				class="inline-flex max-w-full min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5 rounded-2xl border bg-[var(--bg-subtle)] py-1 pr-2.5 pl-1.5 text-xs {s.leads &&
				!work.closed
					? 'border-[var(--text-primary)]'
					: 'border-[var(--border)]'}"
			>
				<SessionMark mark="solid" letter={sessionLetter(i)} />
				{#if s.ref}
					<a
						href="/s/{encodeURIComponent(s.id)}"
						class="font-semibold text-[var(--text-primary)] underline underline-offset-2 [overflow-wrap:anywhere]"
						>{s.name || s.id.slice(0, 8)}</a
					>
				{:else}
					<span class="font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]"
						>{s.name || s.id.slice(0, 8)}</span
					>
				{/if}
				<span data-detail class="text-[var(--text-secondary)]">{detail(s)}</span>
				{#if s.leads && !work.closed}
					<span
						class="rounded-full border border-[var(--text-primary)] px-1.5 text-[11px] leading-[18px] whitespace-nowrap text-[var(--text-primary)]"
						>leads now</span
					>
				{/if}
			</li>
		{/each}
		{#if work.unknown_commits > 0}
			<li
				data-unknown
				class="inline-flex min-w-0 items-center gap-1.5 text-xs text-[var(--text-secondary)]"
			>
				<SessionMark mark="dashed" letter="" />
				{count(work.unknown_commits)} with no session found
			</li>
		{/if}
	</ul>
{/if}
