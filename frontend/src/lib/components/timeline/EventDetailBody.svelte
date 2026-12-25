<script lang="ts">
	import type { TimelineEvent } from '$lib/api-types';
	import ToolCallDetail from './ToolCallDetail.svelte';
	import TodoUpdateDetail from './TodoUpdateDetail.svelte';
	import EventContent from './EventContent.svelte';

	interface Props {
		event: TimelineEvent;
		projectPath?: string | null;
		searchQuery?: string;
	}

	let { event, projectPath = null, searchQuery = '' }: Props = $props();
</script>

{#if event.event_type === 'tool_call'}
	<ToolCallDetail {event} {projectPath} {searchQuery} />
{:else if event.event_type === 'todo_update'}
	{@const todos = Array.isArray(event.metadata?.todos) ? event.metadata.todos : []}
	<TodoUpdateDetail
		{todos}
		action={event.metadata?.action as 'set' | 'merge' | undefined}
		agentSlug={event.metadata?.agent_slug as string | undefined}
		isExpanded={true}
		{searchQuery}
	/>
{:else}
	<EventContent {event} {searchQuery} />
{/if}
