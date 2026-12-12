<script lang="ts">
	import { ExternalLink, Zap } from 'lucide-svelte';
	import type { TimelineEvent } from '$lib/api-types';
	import EventTitle from './EventTitle.svelte';
	import { getEventTags } from './timeline-display';

	interface Props {
		event: TimelineEvent;
		currentAgentId?: string | null;
		agentHref?: (agentId: string) => string | null;
		mainSessionHref?: string | null;
		searchQuery?: string;
	}

	let {
		event,
		currentAgentId = null,
		agentHref,
		mainSessionHref = null,
		searchQuery = ''
	}: Props = $props();

	const skillPath = $derived(
		event.event_type === 'skill_invocation'
			? (event.title?.replace(/^Skill:\s*\/?/, '') ?? '')
			: ''
	);
</script>

{#if event.event_type === 'skill_invocation'}
	{#if skillPath}
		<a
			href="/skills/{encodeURIComponent(skillPath)}"
			class="flex items-center gap-2 text-[var(--accent)] hover:text-[var(--accent)]/80 transition-colors no-underline group"
		>
			<Zap size={18} class="shrink-0" />
			<span>{event.title}</span>
			<ExternalLink size={14} class="opacity-50 group-hover:opacity-100 transition-opacity" />
		</a>
	{:else}
		{event.title}
	{/if}
{:else}
	<!-- The same title, sender and tags as the card -->
	<span class="flex flex-wrap items-center gap-2">
		<EventTitle
			{event}
			{currentAgentId}
			{agentHref}
			{mainSessionHref}
			{searchQuery}
			titleClass=""
		/>
		{#each getEventTags(event) as tag, i (i)}
			<span
				class="max-w-full rounded bg-[var(--bg-muted)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--text-secondary)] [overflow-wrap:anywhere]"
			>
				{tag}
			</span>
		{/each}
	</span>
{/if}
