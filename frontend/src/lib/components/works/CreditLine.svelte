<script lang="ts">
	import type { Work, WorkCommit } from '$lib/api-types';
	import { credit } from '$lib/utils/works-chain';
	import { ago } from '$lib/utils/works-view';
	import SessionMark from './SessionMark.svelte';

	interface Props {
		work: Work;
		commit: WorkCommit;
		now: number;
		showRepo?: boolean;
		/** No link at all, for a line that sits inside a link */
		plain?: boolean;
		/** Where the commit went, from foundWords, said after the time; empty says nothing */
		found?: string;
	}

	let { work, commit, now, showRepo = false, plain = false, found = '' }: Props = $props();

	const who = $derived(credit(work, commit));
	const when = $derived(ago(commit.at, now));
	// `words` starts with `name`, so what follows it is the qualifier
	const rest = $derived(who.words.slice(who.name.length));
	const href = $derived(
		!plain && who.name && who.session?.ref ? `/s/${encodeURIComponent(who.session.id)}` : ''
	);
</script>

<span
	class="inline-flex min-w-0 items-start gap-1.5 text-xs leading-[18px] text-[var(--text-secondary)]"
>
	<SessionMark mark={who.mark} letter={who.letter} />
	<span class="min-w-0 [overflow-wrap:anywhere]">
		{#if href}
			<a {href} class="text-[var(--text-primary)] underline underline-offset-2">{who.name}</a
			>{rest}
		{:else}
			{who.words}
		{/if}
		{#if showRepo && commit.repo}
			<span class="ml-2 text-[var(--text-secondary)]">{commit.repo}</span>
		{/if}
		{#if when}
			<span class="ml-2 text-[var(--text-secondary)]">{when}</span>
		{/if}
		{#if found}
			<span class="ml-2 text-[var(--text-secondary)]">{found}</span>
		{/if}
	</span>
</span>
