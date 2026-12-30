<script lang="ts">
	import { Check } from 'lucide-svelte';
	import type { LiveSessionSummary } from '$lib/api-types';
	import { stopErrorReason } from '$lib/live-session-config';
	import { quietLine } from './conversation-turns';

	interface Props {
		liveStatus: LiveSessionSummary | null;
		endTime?: string | null;
		/** The reader is on a turn older than the one that waits */
		waitingElsewhere: boolean;
		onShowWaiting: () => void;
	}

	let { liveStatus, endTime = null, waitingElsewhere, onShowWaiting }: Props = $props();

	const waiting = $derived(liveStatus?.status === 'waiting');
</script>

<!-- One line in every state, so a change of state never moves the page. Not a live region: polls change it -->
<p
	class="flex min-w-0 min-h-8 items-center gap-2 text-sm text-[var(--text-secondary)] max-md:min-h-11"
	data-turn-status
>
	{#if !waiting}
		{#if liveStatus}
			<Check size={14} class="shrink-0 text-[var(--success)]" aria-hidden="true" />
		{/if}
		<span
			>{quietLine(
				liveStatus?.status ?? null,
				stopErrorReason(liveStatus?.stop_error),
				endTime
			)}</span
		>
	{:else if waitingElsewhere}
		<span class="font-semibold text-[var(--info)]">Claude is waiting for you.</span>
		<button
			type="button"
			class="min-h-8 font-medium text-[var(--info)] underline max-md:min-h-11"
			onclick={onShowWaiting}>Show it</button
		>
	{/if}
</p>
