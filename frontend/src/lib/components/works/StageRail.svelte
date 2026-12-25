<script lang="ts">
	import type { WorkStage } from '$lib/api-types';
	import { railNoted, railStops, railText, type RailStop } from '$lib/utils/works-chain';

	interface Props {
		/** null when the Work's stages were not read */
		stages: WorkStage[] | null;
		size?: 'box' | 'full';
		/** Starts the accessible name, for example the ticket key */
		label?: string;
	}

	let { stages, size = 'full', label = '' }: Props = $props();

	const SIZES = {
		box: {
			dot: 'h-3.5 w-3.5',
			line: 'top-[6px]',
			stage: 'text-[11px] leading-4 whitespace-nowrap',
			small: 'text-[10px] leading-3',
			date: 'min-h-3 whitespace-nowrap overflow-hidden',
			note: 'h-6 overflow-hidden'
		},
		full: {
			dot: 'h-4 w-4',
			line: 'top-[7px]',
			stage: 'text-xs leading-4',
			small: 'text-[11px] leading-4',
			date: 'min-h-4',
			note: 'min-h-4 [overflow-wrap:anywhere]'
		}
	};

	const DOTS: Record<RailStop['state'], string> = {
		filled: 'border-[var(--text-primary)] bg-[var(--text-primary)]',
		hollow: 'border-[var(--text-muted)] bg-[var(--bg-base)]',
		empty: 'border-[var(--border-hover)] bg-[var(--bg-base)]',
		lost: 'border-dashed border-[var(--warning)] bg-[var(--bg-base)]'
	};

	const FURTHEST = '[box-shadow:0_0_0_3px_var(--bg-base),0_0_0_5px_var(--text-primary)]';

	const stops = $derived(stages ? railStops(stages) : []);
	const furthest = $derived(stops.findIndex((stop) => stop.furthest));
	const name = $derived([label, railText(stops)].filter(Boolean).join(': '));
	const look = $derived(SIZES[size]);
	const noted = $derived(size === 'full' || railNoted(stops));
</script>

{#if stages === null}
	<p class="text-xs text-[var(--text-secondary)]">Stages not read</p>
{:else}
	<div role="img" aria-label={name} class="relative grid w-full grid-cols-4">
		<span
			aria-hidden="true"
			class="absolute left-[12.5%] h-0.5 w-[75%] bg-[var(--border-hover)] {look.line}"
		></span>
		{#if furthest > 0}
			<span
				data-line
				data-to={stops[furthest].stage}
				aria-hidden="true"
				style:width="{furthest * 25}%"
				class="absolute left-[12.5%] h-0.5 bg-[var(--text-primary)] {look.line}"
			></span>
		{/if}
		{#each stops as stop (stop.stage)}
			<div
				data-stop={stop.stage}
				data-state={stop.state}
				data-furthest={stop.furthest ? '' : undefined}
				class="min-w-0 px-0.5 text-center"
			>
				<span
					data-dot
					class="relative mx-auto mb-1 block rounded-full border-2 {look.dot} {DOTS[
						stop.state
					]} {stop.furthest ? FURTHEST : ''}"
				></span>
				<div
					class="font-semibold {look.stage} {stop.state === 'filled'
						? 'text-[var(--text-primary)]'
						: 'text-[var(--text-secondary)]'}"
				>
					{stop.label}
				</div>
				<div class="text-[var(--text-secondary)] {look.date} {look.small}">{stop.date}</div>
				{#if noted}
					<div
						data-note
						title={size === 'box' && stop.note ? stop.note : undefined}
						class="{look.note} {look.small} {stop.state === 'lost'
							? 'text-[var(--warning)]'
							: 'text-[var(--text-secondary)]'}"
					>
						{stop.note}
					</div>
				{/if}
			</div>
		{/each}
	</div>
{/if}
