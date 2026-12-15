<script lang="ts">
	// What one Work waits on you for, opened in place from its row on /works
	import { onMount, tick } from 'svelte';
	import type { Work } from '$lib/api-types';
	import { copyToClipboard } from '$lib/utils';
	import type { WaitLine } from '$lib/utils/works-plan';
	import { workHref } from '$lib/utils/works-view';

	interface Props {
		work: Work;
		items: WaitLine[];
		anchor: HTMLElement;
		onclose: () => void;
	}

	let { work, items, anchor, onclose }: Props = $props();

	const SHOW = 3;
	let card = $state<HTMLElement | null>(null);
	let pos = $state({ top: 0, left: 0, below: true, sheet: false, arrow: 24 });
	let copied = $state('');

	async function copy(id: string, text: string) {
		if (await copyToClipboard(text)) {
			copied = id;
			setTimeout(() => (copied = copied === id ? '' : copied), 2500);
		}
	}

	function place() {
		const r = anchor.getBoundingClientRect();
		const vw = window.innerWidth;
		const vh = window.innerHeight;
		if (vw < 640) {
			pos = { top: 0, left: 0, below: true, sheet: true, arrow: 0 };
			return;
		}
		const w = 400;
		const h = card?.offsetHeight ?? 280;
		const left = Math.min(Math.max(12, r.left - 12), vw - w - 12);
		const below = r.bottom + 10 + h < vh - 12 || r.top - 10 - h < 12;
		pos = {
			top: below ? r.bottom + 10 : r.top - 10 - h,
			left,
			below,
			sheet: false,
			arrow: Math.min(Math.max(16, r.left + r.width / 2 - 5 - left), w - 24)
		};
	}

	function close() {
		const el = anchor;
		onclose();
		setTimeout(() => el.focus(), 0);
	}

	onMount(() => {
		place();
		void tick().then(() => {
			place();
			card?.querySelector<HTMLElement>('[data-cloud-title]')?.focus();
		});
		const key = (e: KeyboardEvent) => {
			if (e.key !== 'Escape') return;
			e.preventDefault();
			e.stopPropagation();
			close();
		};
		const down = (e: PointerEvent) => {
			const t = e.target as Node;
			if (card && !card.contains(t) && !anchor.contains(t)) onclose();
		};
		const move = () => place();
		window.addEventListener('keydown', key, true);
		window.addEventListener('pointerdown', down, true);
		window.addEventListener('resize', move);
		window.addEventListener('scroll', move, true);
		return () => {
			window.removeEventListener('keydown', key, true);
			window.removeEventListener('pointerdown', down, true);
			window.removeEventListener('resize', move);
			window.removeEventListener('scroll', move, true);
		};
	});

	const main =
		'inline-flex min-h-9 items-center rounded-lg bg-[var(--text-primary)] px-3 text-[13px] font-medium text-[var(--bg-base)] hover:opacity-90';
	const side =
		'inline-flex min-h-9 items-center rounded-lg border border-[var(--border)] px-3 text-[13px] text-[var(--text-primary)] hover:border-[var(--text-secondary)]';
</script>

{#if pos.sheet}
	<div class="fixed inset-0 z-40 bg-[var(--scrim)]" aria-hidden="true"></div>
{/if}
<div
	bind:this={card}
	role="dialog"
	aria-label="What {work.key} waits on you for"
	data-needs-cloud={work.key}
	class="cloud fixed z-50 border border-[var(--border)] bg-[var(--bg-base)] shadow-[var(--cloud-shadow)] {pos.sheet
		? 'inset-x-0 bottom-0 rounded-t-2xl px-5 pt-3 pb-6'
		: 'w-[400px] rounded-xl p-4'}"
	class:up={!pos.below}
	style={pos.sheet ? '' : `top: ${pos.top}px; left: ${pos.left}px`}
>
	{#if pos.sheet}
		<div
			class="mx-auto mb-3 h-1 w-9 rounded-full bg-[var(--border-hover)]"
			aria-hidden="true"
		></div>
	{:else}
		<span
			aria-hidden="true"
			class="absolute h-2.5 w-2.5 rotate-45 border-[var(--border)] bg-[var(--bg-base)] {pos.below
				? '-top-[6px] border-t border-l'
				: '-bottom-[6px] border-r border-b'}"
			style="left: {pos.arrow}px"
		></span>
	{/if}

	<p
		data-cloud-title
		tabindex="-1"
		class="text-[13px] text-[var(--text-secondary)] focus:outline-none"
	>
		<span class="font-mono">{work.key}</span> waits on you for {items.length === 1
			? 'one thing'
			: `${items.length} things`}
	</p>

	<ul class="mt-2 divide-y divide-[var(--border)]">
		{#each items.slice(0, SHOW) as item (item.id)}
			<li class="py-3 first:pt-1">
				<p class="line-clamp-4 text-sm text-[var(--text-primary)] [overflow-wrap:anywhere]">
					{item.text}
				</p>
				<p class="mt-1 text-xs text-[var(--text-secondary)]">{item.sub}</p>
				<div class="mt-3 flex flex-wrap items-center gap-2">
					{#if item.copy}
						<button type="button" onclick={() => copy(item.id, item.copy!)} class={main}
							>{copied === item.id ? 'Copied' : item.action}</button
						>
					{:else if item.href}
						<a href={item.href} class={main}>{item.action}</a>
					{/if}
					<button
						type="button"
						onclick={() => copy(`q:${item.id}`, item.text)}
						class={side}
						>{copied === `q:${item.id}` ? 'Copied' : 'Copy the question'}</button
					>
				</div>
			</li>
		{/each}
	</ul>

	<div class="mt-1 flex items-center gap-2 border-t border-[var(--border)] pt-3">
		<a
			href={workHref(work)}
			class="inline-flex min-h-9 items-center text-[13px] text-[var(--text-primary)] underline-offset-2 hover:underline"
			>{items.length > SHOW ? `All ${items.length} in ${work.key}` : `Open ${work.key}`}</a
		>
		<button
			type="button"
			onclick={close}
			class="ml-auto inline-flex min-h-9 items-center px-2 text-[13px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
			>Later</button
		>
	</div>
</div>

<style>
	.cloud {
		animation: grow 0.18s cubic-bezier(0.2, 0.8, 0.2, 1);
		transform-origin: 24px 0;
	}
	.cloud.up {
		transform-origin: 24px 100%;
	}
	@keyframes grow {
		from {
			opacity: 0;
			transform: scale(0.94);
		}
		to {
			opacity: 1;
			transform: none;
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.cloud {
			animation: none;
		}
	}
</style>
