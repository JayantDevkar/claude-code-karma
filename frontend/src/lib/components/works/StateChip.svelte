<script lang="ts">
	import type { ViewTone } from '$lib/utils/works-view';

	interface Props {
		tone: ViewTone;
		label: string;
	}

	let { tone, label }: Props = $props();

	const TONE_CLASSES: Record<ViewTone, string> = {
		needs: 'bg-[var(--accent-subtle)] text-[var(--accent)] border-[var(--accent)]/40',
		working: 'bg-[var(--success-subtle)] text-[var(--success)] border-[var(--success)]/40',
		waiting: 'bg-[var(--info-subtle)] text-[var(--info)] border-[var(--info)]/40',
		open: 'bg-[var(--warning-subtle)] text-[var(--warning)] border-[var(--warning)]/40',
		idle: 'bg-[var(--bg-muted)] text-[var(--text-secondary)] border-[var(--border)]'
	};
</script>

<span
	data-tone={tone}
	class="inline-flex items-center whitespace-nowrap rounded-full border px-2 py-0.5 text-[11px] font-medium {TONE_CLASSES[
		tone
	]}">{label}</span
>
