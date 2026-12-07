<script lang="ts">
	import { Copy } from 'lucide-svelte';
	import { copyToClipboard } from '$lib/utils';

	interface Props {
		text: string;
		label: string;
	}

	let { text, label }: Props = $props();

	let status = $state<'' | 'copied' | 'failed'>('');
	let reset: ReturnType<typeof setTimeout> | undefined;

	$effect(() => () => clearTimeout(reset));

	async function copy() {
		status = (await copyToClipboard(text)) ? 'copied' : 'failed';
		clearTimeout(reset);
		reset = setTimeout(() => (status = ''), 3000);
	}
</script>

<div class="flex flex-wrap items-start gap-2">
	<code
		class="min-w-0 flex-1 basis-56 rounded-md border border-[var(--border)] bg-[var(--bg-muted)] px-2.5 py-2 font-mono text-xs whitespace-pre-wrap text-[var(--text-primary)] [overflow-wrap:anywhere]"
		>{text}</code
	>
	<button
		type="button"
		onclick={copy}
		class="inline-flex min-h-11 items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--bg-base)] px-3 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-muted)] hover:text-[var(--text-primary)]"
	>
		<Copy size={13} aria-hidden="true" />
		Copy {label}
	</button>
	<span
		aria-live="polite"
		class="inline-flex min-h-11 items-center text-xs {status === 'failed'
			? 'text-[var(--error)]'
			: 'text-[var(--success)]'}"
		>{status === 'copied' ? 'Copied' : status === 'failed' ? 'Copy failed' : ''}</span
	>
</div>
