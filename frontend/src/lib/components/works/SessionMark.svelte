<script lang="ts">
	interface Props {
		mark: 'solid' | 'ring' | 'dashed';
		/** The session's letter; empty when no session is known */
		letter: string;
	}

	let { mark, letter }: Props = $props();

	const SHAPES: Record<Props['mark'], string> = {
		solid: 'bg-[var(--text-secondary)] text-[var(--bg-base)]',
		ring: 'border-2 border-[var(--text-secondary)] text-[var(--text-secondary)]',
		dashed: 'border-2 border-dashed border-[var(--text-muted)] text-[var(--text-secondary)]'
	};
</script>

<span
	data-mark={mark}
	aria-hidden="true"
	class="inline-flex h-[18px] min-w-[18px] shrink-0 items-center justify-center rounded-full text-[10px] leading-none font-bold {SHAPES[
		mark
	]}">{letter || '?'}</span
>
