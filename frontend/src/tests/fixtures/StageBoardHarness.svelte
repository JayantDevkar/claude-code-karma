<script lang="ts">
	import StageBoard, { type BoardRow } from '$lib/components/works/StageBoard.svelte';

	interface Props {
		rows: BoardRow[];
		chip: 'repo' | 'title' | 'key';
		now: number;
		caption?: string;
	}

	let { rows, chip, now, caption = 'How far every ticket has got' }: Props = $props();
</script>

{#snippet head(row: BoardRow)}
	<a href="/head/{row.id}" data-head={row.id}>head of {row.id}</a>
{/snippet}

<StageBoard {rows} {head} {chip} {now} {caption} />
