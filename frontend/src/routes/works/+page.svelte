<script lang="ts">
	import { onMount } from 'svelte';
	import {
		ExternalLink,
		RefreshCw,
		GitBranch,
		GitPullRequest,
		FolderGit2,
		Info,
		Link2,
		TriangleAlert
	} from 'lucide-svelte';
	import PageHeader from '$lib/components/layout/PageHeader.svelte';
	import EmptyState from '$lib/components/ui/EmptyState.svelte';
	import type { Work, WorkSessionRef, WorksResponse } from '$lib/api-types';
	import { API_BASE } from '$lib/config';
	import {
		branchMark,
		isMissingBranch,
		isWorktreePath,
		peerExchange,
		shortWhere,
		ticketBranches
	} from '$lib/utils/works';

	let { data } = $props();

	// A refreshed answer replaces the streamed one
	let latest = $state<WorksResponse | null>(null);
	let refreshing = $state(false);
	let now = $state(Date.now());

	async function reload(force: boolean) {
		refreshing = force;
		try {
			const params = new URLSearchParams();
			if (data.showClosed) params.set('all', 'true');
			if (force) params.set('refresh', 'true');
			const res = await fetch(`${API_BASE}/works${params.size ? `?${params}` : ''}`);
			if (res.ok) latest = await res.json();
		} catch {
			// Keep what is on screen; the next poll tries again
		} finally {
			refreshing = false;
		}
	}

	onMount(() => {
		// Peers change state while you watch; the API caches local-agent, so polling is cheap
		const poll = setInterval(() => reload(false), 60_000);
		const tick = setInterval(() => (now = Date.now()), 15_000);
		return () => {
			clearInterval(poll);
			clearInterval(tick);
		};
	});

	function ago(iso: string): string {
		const s = Math.max(0, Math.round((now - Date.parse(iso)) / 1000));
		if (s < 60) return 'just now';
		if (s < 3600) return `${Math.floor(s / 60)}m ago`;
		return `${Math.floor(s / 3600)}h ago`;
	}

	function day(date: string): string {
		if (!date) return '';
		const d = new Date(`${date}T00:00:00`);
		return Number.isNaN(d.getTime())
			? date
			: d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
	}

	// A sub-ticket lives under the same Linear workspace as its parent
	function linearUrl(work: Work, key: string): string | null {
		const base = work.url.match(/^(https:\/\/linear\.app\/[^/]+\/issue\/)/)?.[1];
		return base ? `${base}${key}` : null;
	}

	const STATE_TONE: Record<string, { dot: string; text: string; pulse?: boolean }> = {
		busy: { dot: 'var(--success)', text: 'working', pulse: true },
		idle: { dot: 'var(--warning)', text: 'idle' },
		blocked: { dot: 'var(--warning)', text: 'blocked' },
		'not running': { dot: 'var(--text-faint)', text: 'not running' }
	};

	function tone(state: string | null | undefined) {
		if (!state) return null;
		return STATE_TONE[state] ?? { dot: 'var(--text-faint)', text: state };
	}
</script>

{#snippet stateDot(state: string | null | undefined)}
	{@const t = tone(state)}
	{#if t}
		<span class="inline-flex items-center gap-1.5 text-xs text-[var(--text-muted)]">
			<span
				class="h-2 w-2 shrink-0 rounded-full {t.pulse ? 'animate-pulse' : ''}"
				style="background: {t.dot}"
			></span>
			{t.text}
		</span>
	{/if}
{/snippet}

{#snippet sessionLink(name: string, uuid: string, ref: WorkSessionRef | null)}
	{#if ref}
		<a
			href="/s/{uuid}"
			class="font-medium text-[var(--accent)] hover:underline"
			title={ref.title ? `${name}: ${ref.title}` : name}
			>{name || ref.title || uuid.slice(0, 8)}</a
		>
	{:else if name}
		<span
			class="font-medium text-[var(--text-primary)]"
			title="This session is not in karma yet">{name}</span
		>
	{:else}
		<span class="text-[var(--text-muted)]">unknown</span>
	{/if}
{/snippet}

{#snippet workCard(work: Work, joined: boolean)}
	<section
		class="rounded-lg border border-[var(--border)] bg-[var(--bg-base)] {work.closed
			? 'opacity-70'
			: ''}"
		data-work={work.key}
	>
		<header
			class="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--border)] px-5 py-4"
		>
			<div class="min-w-0">
				<div class="flex flex-wrap items-center gap-2 text-xs">
					{#if work.url}
						<a
							href={work.url}
							target="_blank"
							rel="noopener noreferrer"
							class="inline-flex items-center gap-1 font-mono font-medium text-[var(--accent)] hover:underline"
							>{work.key}<ExternalLink size={12} /></a
						>
					{:else}
						<span class="font-mono font-medium">{work.key}</span>
					{/if}
					<span class="text-[var(--text-muted)]">
						{work.closed ? `closed ${day(work.closed)}` : `opened ${day(work.opened)}`}
					</span>
				</div>
				<h2
					class="mt-1 text-lg font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]"
				>
					{work.title || work.key}
				</h2>
			</div>
			<div class="flex flex-col items-start gap-1 text-sm sm:items-end">
				<span class="text-xs uppercase tracking-wide text-[var(--text-muted)]">Led by</span>
				<span class="flex items-center gap-2">
					{@render sessionLink(work.lead, work.lead_session, work.lead_session_ref)}
					{@render stateDot(work.lead_state)}
				</span>
				{#if work.lead_session_ref?.title && work.lead_session_ref.title !== work.lead}
					<span class="max-w-[22rem] truncate text-xs text-[var(--text-muted)]"
						>{work.lead_session_ref.title}</span
					>
				{/if}
			</div>
		</header>

		<!-- Tickets -->
		<div class="overflow-x-auto">
			<table class="w-full min-w-[52rem] table-fixed text-sm">
				<colgroup>
					<col class="w-[36%]" />
					<col class="w-[8.5rem]" />
					<col class="w-[9.5rem]" />
					<col />
				</colgroup>
				<thead>
					<tr
						class="border-b border-[var(--border)] text-left text-xs text-[var(--text-muted)]"
					>
						<th class="px-5 py-2 font-medium">Ticket</th>
						<th class="px-3 py-2 font-medium">Repo</th>
						<th class="px-3 py-2 font-medium">Status</th>
						<th class="px-3 py-2 font-medium">Branch, PR and worktree</th>
					</tr>
				</thead>
				<tbody>
					{#each work.tickets as ticket (ticket.key)}
						{@const external = linearUrl(work, ticket.key)}
						{@const branches = ticketBranches(ticket, joined)}
						<tr class="border-b border-[var(--border)] align-top last:border-0">
							<td class="px-5 py-3">
								{#if ticket.karma_ticket}
									<a
										href="/tickets/{ticket.karma_ticket
											.provider}/{encodeURIComponent(
											ticket.karma_ticket.external_key
										)}"
										class="font-mono text-xs font-medium text-[var(--accent)] hover:underline"
										>{ticket.key}</a
									>
								{:else if external}
									<a
										href={external}
										target="_blank"
										rel="noopener noreferrer"
										class="font-mono text-xs font-medium text-[var(--accent)] hover:underline"
										>{ticket.key}</a
									>
								{:else}
									<span class="font-mono text-xs font-medium">{ticket.key}</span>
								{/if}
								<div
									class="mt-0.5 text-[var(--text-primary)] [overflow-wrap:anywhere]"
								>
									{ticket.title}
								</div>
							</td>
							<td class="px-3 py-3 font-mono text-xs text-[var(--text-secondary)]"
								>{ticket.repo}</td
							>
							<td class="px-3 py-3">
								{#if ticket.status}
									<span
										class="whitespace-nowrap rounded-full bg-[var(--bg-muted)] px-2 py-0.5 text-xs text-[var(--text-secondary)]"
										>{ticket.status}</span
									>
								{/if}
							</td>
							<td class="px-3 py-3">
								{#if branches.length}
									<ul class="space-y-1.5">
										{#each branches as branch, i (i)}
											{@const mark = branchMark(branch, ticket.repo)}
											<li class="min-w-0 text-xs">
												<div
													class="flex flex-wrap items-center gap-x-3 gap-y-1"
												>
													<span
														class="inline-flex items-center gap-1 font-mono text-[var(--text-primary)]"
													>
														<GitBranch
															size={12}
															class="shrink-0 text-[var(--text-muted)]"
														/>
														{branch.name}
													</span>
													{#if mark}
														<span
															class="inline-flex items-center gap-1 rounded-full border border-[var(--border)] px-1.5 text-[11px] leading-[18px] text-[var(--text-secondary)]"
															title={branch.linked
																? `Linked to ${ticket.key} by hand; the branch is in ${branch.repo || ticket.repo}`
																: `The branch is in ${branch.repo}`}
														>
															{#if branch.linked}<Link2
																	size={11}
																	class="shrink-0"
																/>{/if}
															{mark}
														</span>
													{/if}
													{#if branch.pr}
														<span
															class="inline-flex items-center gap-1 text-[var(--text-secondary)]"
														>
															<GitPullRequest
																size={12}
																class="shrink-0 text-[var(--text-muted)]"
															/>
															{branch.pr}
														</span>
													{/if}
												</div>
												{#if branch.where && isWorktreePath(branch.where)}
													<div
														class="mt-0.5 flex min-w-0 items-center gap-1 text-[var(--text-muted)]"
														title={branch.where}
													>
														<FolderGit2 size={12} class="shrink-0" />
														<span class="truncate font-mono"
															>{shortWhere(branch.where)}</span
														>
													</div>
												{:else if branch.where && isMissingBranch(branch.where)}
													<div
														class="mt-0.5 flex min-w-0 items-center gap-1 text-[var(--warning)]"
													>
														<TriangleAlert size={12} class="shrink-0" />
														<span>{branch.where}</span>
													</div>
												{:else if branch.where}
													<div class="mt-0.5 text-[var(--text-muted)]">
														{branch.where}
													</div>
												{/if}
											</li>
										{/each}
									</ul>
								{:else}
									<span class="text-xs text-[var(--text-muted)]">
										{joined ? 'No branch names this ticket yet' : '—'}
									</span>
								{/if}
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>

		<!-- Peers -->
		<footer class="border-t border-[var(--border)] px-5 py-3">
			<div class="mb-2 text-xs uppercase tracking-wide text-[var(--text-muted)]">Peers</div>
			{#if work.peers.length}
				<ul class="grid gap-x-6 gap-y-2 sm:grid-cols-2 lg:grid-cols-3">
					{#each work.peers as peer (peer.session_id || peer.name)}
						{@const talk = peerExchange(peer)}
						<li class="min-w-0 text-sm">
							<div class="flex flex-wrap items-center gap-2">
								<span class="font-mono text-xs text-[var(--text-secondary)]"
									>{peer.repo}</span
								>
								{@render sessionLink(peer.name, peer.session_id, peer.session)}
								{@render stateDot(peer.state)}
							</div>
							{#if peer.needs}
								<div class="mt-0.5 text-xs text-[var(--warning)]">
									Waiting on {peer.needs}
								</div>
							{/if}
							{#if talk}
								<div
									class="mt-1 space-y-0.5 text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]"
								>
									<p class="line-clamp-2" title={talk.asked.text}>
										<span class="text-[var(--text-muted)]"
											>asked{talk.asked.when
												? ` ${talk.asked.when}`
												: ''}{talk.asked.by
												? ` by ${talk.asked.by}`
												: ''}:</span
										>
										{talk.asked.text}
									</p>
									{#if talk.replied}
										<p class="line-clamp-2" title={talk.replied.text}>
											<span class="text-[var(--text-muted)]"
												>replied{talk.replied.when
													? ` ${talk.replied.when}`
													: ''}:</span
											>
											{talk.replied.text}
										</p>
									{:else}
										<p class="text-[var(--text-muted)] italic">no reply yet</p>
									{/if}
								</div>
							{/if}
						</li>
					{/each}
				</ul>
			{:else}
				<p class="text-xs text-[var(--text-muted)]">
					{joined
						? 'No peers recorded yet.'
						: 'Peers show here once local-agent can print them.'}
				</p>
			{/if}
		</footer>
	</section>
{/snippet}

<div class="space-y-6">
	<PageHeader
		title="Works"
		subtitle="Each Work: the goal, the session leading it, and who is working on what."
		iconName="works"
		iconColor="--nav-indigo"
		breadcrumbs={[{ label: 'Home', href: '/' }, { label: 'Works' }]}
	>
		{#snippet headerRight()}
			<div class="flex items-center gap-3 text-xs text-[var(--text-muted)]">
				<a
					href={data.showClosed ? '/works' : '/works?closed=1'}
					class="rounded-md border border-[var(--border)] px-2.5 py-1.5 hover:text-[var(--text-primary)]"
					data-sveltekit-replacestate
				>
					{data.showClosed ? 'Hide closed' : 'Show closed'}
				</a>
				<button
					type="button"
					onclick={() => reload(true)}
					disabled={refreshing}
					class="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] px-2.5 py-1.5 hover:text-[var(--text-primary)] disabled:opacity-60"
					title="Ask local-agent again for branches, PRs and peer states"
				>
					<RefreshCw size={13} class={refreshing ? 'animate-spin' : ''} />
					Refresh
				</button>
			</div>
		{/snippet}
	</PageHeader>

	{#await data.works}
		<div class="space-y-4" aria-busy="true" aria-label="Loading Works">
			{#each [0, 1] as i (i)}
				<div
					class="h-48 animate-pulse rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)]"
				></div>
			{/each}
		</div>
	{:then streamed}
		{@const res = latest ?? streamed}
		{#if !res}
			<EmptyState
				title="Could not load Works"
				description="Karma's API did not answer. Check that it is running, then refresh."
			/>
		{:else}
			{#if res.source === 'records' && res.detail}
				<div
					class="flex items-start gap-2 rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] px-4 py-3 text-sm text-[var(--text-secondary)]"
				>
					<Info size={16} class="mt-0.5 shrink-0 text-[var(--text-muted)]" />
					<span>{res.detail}</span>
				</div>
			{/if}
			{#if res.works.length === 0}
				<EmptyState
					title={data.showClosed ? 'No Works yet' : 'No open Works'}
					description="local-agent records a Work with `local-agent work sync`; it shows here once recorded."
				/>
			{:else}
				<div class="space-y-5">
					{#each res.works as work (work.key)}
						{@render workCard(work, res.source === 'local-agent')}
					{/each}
				</div>
			{/if}
			<p class="text-xs text-[var(--text-muted)]">
				Read from local-agent {ago(res.fetched_at)}. Karma never changes a Work.
			</p>
		{/if}
	{/await}
</div>
