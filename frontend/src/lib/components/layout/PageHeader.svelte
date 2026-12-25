<script lang="ts">
	import type { ComponentType, Snippet } from 'svelte';
	import KarmaIcon from '$lib/components/icons/Icon.svelte';

	interface Breadcrumb {
		label: string;
		href?: string;
	}

	interface MetadataItem {
		icon?: ComponentType;
		text: string;
		title?: string;
		class?: string;
		href?: string;
	}

	interface Props {
		title: string;
		icon?: ComponentType;
		iconName?: string; // hand-drawn icon name (preferred over icon)
		iconColor?: string; // CSS color variable name, e.g., '--subagent-plan'
		iconColorRaw?: { color: string; subtle: string }; // Raw color values (e.g., OKLCH)
		breadcrumbs?: Breadcrumb[];
		subtitle?: string;
		/** For a subtitle that is a path or an id */
		subtitleMono?: boolean;
		metadata?: MetadataItem[];
		/** First on the facts line, before metadata */
		metaLead?: Snippet;
		badges?: Snippet;
		headerRight?: Snippet;
		class?: string;
	}

	let {
		title,
		icon: LucideIcon,
		iconName,
		iconColor,
		iconColorRaw,
		breadcrumbs = [],
		subtitle,
		subtitleMono = false,
		metaLead,
		metadata = [],
		badges,
		headerRight,
		class: className
	}: Props = $props();
</script>

<div class={className}>
	<!-- Breadcrumb Navigation -->
	{#if breadcrumbs.length > 0}
		<div
			class="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-xs text-[var(--text-secondary)] mb-4"
		>
			{#each breadcrumbs as crumb, i}
				{#if i > 0}
					<span class="text-[var(--text-faint)]">/</span>
				{/if}
				{#if crumb.href}
					<a
						href={crumb.href}
						class="min-w-0 [overflow-wrap:anywhere] hover:text-[var(--text-primary)] transition-colors"
						style="transition-duration: var(--duration-fast); transition-timing-function: var(--ease);"
					>
						{crumb.label}
					</a>
				{:else}
					<span
						class="min-w-0 [overflow-wrap:anywhere] text-[var(--text-primary)] font-medium"
						>{crumb.label}</span
					>
				{/if}
			{/each}
		</div>
	{/if}

	<!-- Page Header -->
	<div class="mb-6 pb-6 border-b border-[var(--border)]">
		<div class="flex flex-wrap items-start gap-4">
			<!-- Icon -->
			{#if iconName || LucideIcon}
				<div
					class="
						inline-flex items-center justify-center
						w-12 h-12
						border
						rounded-[var(--radius-md)]
						shrink-0
					"
					style={iconColorRaw
						? `background-color: ${iconColorRaw.subtle}; border-color: ${iconColorRaw.color}; color: ${iconColorRaw.color};`
						: iconColor
							? `background-color: var(${iconColor}-subtle); border-color: var(${iconColor}); color: var(${iconColor});`
							: 'background-color: var(--bg-subtle); border-color: var(--border); color: var(--text-muted);'}
				>
					{#if iconName}
						<KarmaIcon name={iconName} size={24} strokeWidth={1.5} />
					{:else if LucideIcon}
						<LucideIcon size={24} strokeWidth={2} />
					{/if}
				</div>
			{/if}

			<!-- Title and Content -->
			<!-- The basis is the least width a title keeps before the actions wrap below it -->
			<div class="min-w-0 grow basis-48 sm:basis-80">
				<div class="flex flex-wrap items-center gap-x-3 gap-y-2">
					<h1
						class="max-w-full min-w-0 text-2xl font-semibold tracking-tight text-balance break-words text-[var(--text-primary)]"
					>
						{title}
					</h1>
					{#if badges}
						{@render badges()}
					{/if}
				</div>
				{#if subtitle}
					<p
						class="mt-1 max-w-[65ch] [overflow-wrap:anywhere] text-[var(--text-muted)] {subtitleMono
							? 'font-mono text-xs'
							: 'text-sm'}"
					>
						{subtitle}
					</p>
				{/if}

				{#if metadata.length > 0 || metaLead}
					<div
						class="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-[var(--text-muted)]"
					>
						{@render metaLead?.()}
						{#each metadata as item, i (i)}
							{#if item.href}
								<a
									href={item.href}
									class="flex items-center gap-1.5 hover:text-[var(--accent)] transition-colors {item.class ||
										''}"
								>
									{#if item.icon}
										{@const ItemIcon = item.icon}
										<ItemIcon size={12} strokeWidth={2} class="shrink-0" />
									{/if}
									<span class="min-w-0 [overflow-wrap:anywhere]">{item.text}</span
									>
								</a>
							{:else}
								<div
									class="flex min-w-0 items-center gap-1.5 {item.class || ''}"
									title={item.title}
								>
									{#if item.icon}
										{@const ItemIcon = item.icon}
										<ItemIcon size={12} strokeWidth={2} class="shrink-0" />
									{/if}
									<span class="min-w-0 [overflow-wrap:anywhere]">{item.text}</span
									>
								</div>
							{/if}
						{/each}
					</div>
				{/if}
			</div>

			<!-- Right Side Content (e.g., Model Badge) -->
			{#if headerRight}
				<!-- As tall as the title's line, so both sit on one centre -->
				<div class="flex min-h-8 max-w-full items-center">
					{@render headerRight()}
				</div>
			{/if}
		</div>
	</div>
</div>
