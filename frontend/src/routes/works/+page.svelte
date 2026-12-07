<script lang="ts">
	import { onMount } from 'svelte';
	import {
		Check,
		ChevronRight,
		Clock,
		ExternalLink,
		Info,
		Minus,
		TriangleAlert
	} from 'lucide-svelte';
	import EmptyState from '$lib/components/ui/EmptyState.svelte';
	import type { Work, WorkPeer, WorkStep, WorksResponse } from '$lib/api-types';
	import { API_BASE } from '$lib/config';
	import {
		STEP_NAMES,
		branchMark,
		elapsed,
		exchangeTime,
		handBack,
		isMissingBranch,
		leadStatus,
		peerStatus,
		replyText,
		requestText,
		stepMark,
		stepTitle,
		ticketBranches,
		trackRows,
		type Tone
	} from '$lib/utils/works';

	let { data } = $props();

	// A polled answer replaces the streamed one
	let latest = $state<WorksResponse | null>(null);
	let now = $state(Date.now());
	// Open rows and ticket lists, keyed "<work>/<repo>" and "<work>/tickets"
	let open = $state<Record<string, boolean>>({});

	async function reload() {
		try {
			const res = await fetch(`${API_BASE}/works${data.showClosed ? '?all=true' : ''}`);
			if (res.ok) latest = await res.json();
		} catch {
			// Keep what is on screen; the next poll tries again
		}
	}

	onMount(() => {
		// Peers move between steps while you watch; the API caches local-agent, so polling is cheap
		const poll = setInterval(reload, 60_000);
		const tick = setInterval(() => (now = Date.now()), 15_000);
		return () => {
			clearInterval(poll);
			clearInterval(tick);
		};
	});

	const toggle = (id: string) => (open[id] = !open[id]);

	function day(date: string): string {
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

	function stepsSummary(peer: WorkPeer): string {
		return (peer.steps ?? [])
			.map((s) => stepTitle(s, stepMark(s, peer)).split(' · ')[0])
			.join(', ');
	}

	const canOpen = (peer: WorkPeer | null) =>
		!!(peer?.asked || peer?.ready_for_you || peer?.needs);
</script>

{#snippet chip(tone: Tone, label: string)}
	<span class="chip chip-{tone}">{label}</span>
{/snippet}

{#snippet mark(step: WorkStep | undefined, peer: WorkPeer)}
	{#if step}
		{@const kind = stepMark(step, peer)}
		<span class="stp" title={stepTitle(step, kind)} aria-hidden="true">
			<span class="mk mk-{kind}">
				{#if kind === 'done'}<Check size={14} strokeWidth={2.5} />
				{:else if kind === 'waiting'}<Clock size={16} strokeWidth={2.25} />
				{:else if kind === 'skipped'}<Minus size={14} />
				{:else if kind === 'needs'}?{/if}
			</span>
		</span>
	{:else}
		<span class="stp" aria-hidden="true"></span>
	{/if}
{/snippet}

{#snippet rowCells(repo: string, peer: WorkPeer | null, openable: boolean)}
	{@const st = peer ? peerStatus(peer, now) : null}
	<span class="chev"
		>{#if openable}<ChevronRight size={16} />{/if}</span
	>
	<span class="repo" title={peer?.name ? `${repo}: ${peer.name}` : repo}>{repo || 'no repo'}</span
	>
	<span class="steps">
		{#if peer?.steps?.length}
			{#each STEP_NAMES as name (name)}
				{@render mark(
					peer.steps.find((s) => s.name === name),
					peer
				)}
			{/each}
			<span class="sr-only">{stepsSummary(peer)}</span>
		{:else if peer?.steps}
			<span class="lbl none">no request yet</span>
		{/if}
	</span>
	<span class="status">
		{#if st}
			{@render chip(st.tone, st.label)}
			{#if st.note}<span class="lbl">{st.note}</span>{/if}
			{#if st.text}<span class="txt" title={st.text}>{st.text}</span>{/if}
		{:else}
			<span class="sec">No peer</span>
		{/if}
	</span>
{/snippet}

{#snippet detail(peer: WorkPeer)}
	{@const back = handBack(peer.ready_for_you)}
	<dl class="detail">
		{#if peer.needs}
			<dt class="lbl">Asks you</dt>
			<dd>{peer.needs}</dd>
		{/if}
		{#if peer.asked}
			{@const reply = replyText(peer)}
			<dt class="lbl">Request</dt>
			<dd>
				<span class="lbl"
					>{exchangeTime(peer.asked_at)}{peer.asked_by
						? ` · from ${peer.asked_by}`
						: ''}</span
				>
				<p class="text">{requestText(peer)}</p>
			</dd>
			<dt class="lbl">Reply</dt>
			<dd>
				{#if reply}
					<span class="lbl">{exchangeTime(peer.replied_at)}</span>
					<p class="text">{reply}</p>
				{:else}
					<span class="sec">No reply yet</span>
				{/if}
			</dd>
		{/if}
		{#if back}
			<dt class="lbl">For you</dt>
			<dd>
				{#if back.intro}<p class="intro">{back.intro}</p>{/if}
				<ol>
					{#each back.steps as step, i (i)}<li>{step}</li>{/each}
				</ol>
			</dd>
		{/if}
		{#if peer.session}
			<dt class="lbl">Session</dt>
			<dd>
				<a href="/s/{peer.session_id}" class="link">{peer.name || peer.session.title}</a>
			</dd>
		{/if}
	</dl>
{/snippet}

{#snippet tickets(work: Work, joined: boolean)}
	{@const tid = `${work.key}/tickets`}
	<button type="button" class="fold" aria-expanded={!!open[tid]} onclick={() => toggle(tid)}>
		<span class="chev"><ChevronRight size={16} /></span>
		<span class="cap">Tickets</span><span class="lbl">{work.tickets.length}</span>
	</button>
	{#if open[tid]}
		<div class="card tk">
			{#each trackRows(work).filter((r) => r.tickets.length) as row (row.repo)}
				<div class="tk-group">
					<div class="tk-repo">{row.repo || 'no repo'}</div>
					{#each row.tickets as ticket (ticket.key)}
						{@const external = linearUrl(work, ticket.key)}
						{@const branches = ticketBranches(ticket, joined)}
						<div class="tk-row">
							<span class="mono">
								{#if ticket.karma_ticket}
									<a
										class="link"
										href="/tickets/{ticket.karma_ticket
											.provider}/{encodeURIComponent(
											ticket.karma_ticket.external_key
										)}">{ticket.key}</a
									>
								{:else if external}
									<a
										class="link"
										href={external}
										target="_blank"
										rel="noopener noreferrer">{ticket.key}</a
									>
								{:else}{ticket.key}{/if}
							</span>
							<span class="tk-title">{ticket.title}</span>
							<span class="sec">{ticket.status}</span>
							<span class="tk-br">
								{#each branches as branch, i (i)}
									{@const where = branchMark(branch, ticket.repo)}
									<span>
										<span class="mono">{branch.name}</span>
										{#if branch.pr}<span class="sec">{branch.pr}</span>{/if}
										{#if where}<span class="lbl">{where}</span>{/if}
										{#if isMissingBranch(branch.where)}<span class="sec"
												>{branch.where}</span
											>{/if}
									</span>
								{:else}
									<span class="lbl">{joined ? 'no branch' : '—'}</span>
								{/each}
							</span>
						</div>
					{/each}
				</div>
			{/each}
		</div>
	{/if}
{/snippet}

{#snippet workBlock(work: Work, joined: boolean)}
	{@const lead = leadStatus(work.lead_state)}
	{@const rows = trackRows(work)}
	<section class="work" class:closed={!!work.closed} data-work={work.key}>
		<h2 class="title">
			{#if work.url}
				<a class="key" href={work.url} target="_blank" rel="noopener noreferrer"
					>{work.key}<ExternalLink size={14} /></a
				>
			{:else}
				<span class="key">{work.key}</span>
			{/if}
			{work.title || work.key}
			{#if work.closed}<span class="lbl">closed {day(work.closed)}</span>{/if}
		</h2>
		{#if work.lead}
			<div class="lead">
				<span class="lbl">Lead</span>
				{#if work.lead_session_ref}
					<a class="who link" href="/s/{work.lead_session}">{work.lead}</a>
				{:else}
					<span class="who">{work.lead}</span>
				{/if}
				{#if lead}{@render chip(lead.tone, lead.label)}{/if}
			</div>
		{/if}

		{#if rows.length}
			<div class="card tracks">
				<div class="trk hd" aria-hidden="true">
					<span></span>
					<span class="lbl">Repo</span>
					<span class="steps"
						>{#each STEP_NAMES as name (name)}<span class="lbl">{name}</span
							>{/each}</span
					>
					<span class="lbl">Status</span>
				</div>
				{#each rows as row (row.repo)}
					{@const id = `${work.key}/${row.repo}`}
					{@const openable = canOpen(row.peer)}
					<div class="item">
						{#if openable && row.peer}
							<button
								type="button"
								class="trk row"
								aria-expanded={!!open[id]}
								onclick={() => toggle(id)}
							>
								{@render rowCells(row.repo, row.peer, true)}
							</button>
							{#if open[id]}{@render detail(row.peer)}{/if}
						{:else}
							<div class="trk">{@render rowCells(row.repo, row.peer, false)}</div>
						{/if}
					</div>
				{/each}
				{#each work.problems ?? [] as problem, i (i)}
					<div class="problem"><TriangleAlert size={16} />{problem}</div>
				{/each}
			</div>
		{/if}

		{#if work.tickets.length}{@render tickets(work, joined)}{/if}
	</section>
{/snippet}

<div class="works">
	{#await data.works}
		<div class="pagebar"><h1 class="cap">Works</h1></div>
		<div class="skeleton" aria-busy="true" aria-label="Loading Works"></div>
	{:then streamed}
		{@const res = latest ?? streamed}
		{@const read = res ? elapsed(res.fetched_at, now) : ''}
		<div class="pagebar">
			<h1 class="cap">Works</h1>
			{#if res}
				<span class="lbl"
					>{res.works.filter((w) => !w.closed).length} open · read {read &&
					read !== 'just now'
						? `${read} ago`
						: 'just now'}</span
				>
			{/if}
			<a
				class="lbl link toggle"
				href={data.showClosed ? '/works' : '/works?closed=1'}
				data-sveltekit-replacestate>{data.showClosed ? 'Hide closed' : 'Show closed'}</a
			>
		</div>
		{#if !res}
			<EmptyState
				title="Could not load Works"
				description="Karma's API did not answer. Check that it is running, then reload the page."
			/>
		{:else}
			{#if res.source === 'records' && res.detail}
				<div class="notice"><Info size={16} /><span>{res.detail}</span></div>
			{/if}
			{#if res.works.length === 0}
				<EmptyState
					title={data.showClosed ? 'No Works yet' : 'No open Works'}
					description="local-agent records a Work with `local-agent work sync`; it shows here once recorded."
				/>
			{:else}
				{#each res.works as work (work.key)}
					{@render workBlock(work, res.source === 'local-agent')}
				{/each}
			{/if}
		{/if}
	{/await}
</div>

<style>
	/* Three sizes (18 title, 14 text, 12 times and labels), three text colours, colour only on state */
	.works {
		font-size: 14px;
		line-height: 20px;
		color: var(--text-primary);
	}
	.cap {
		margin: 0;
		font-size: 12px;
		line-height: 16px;
		font-weight: 600;
		letter-spacing: 0.06em;
		text-transform: uppercase;
		color: var(--text-muted);
	}
	.lbl {
		font-size: 12px;
		line-height: 16px;
		color: var(--text-muted);
		white-space: nowrap;
	}
	.sec {
		color: var(--text-secondary);
	}
	.mono {
		font-family: var(--font-mono);
	}
	.link {
		color: inherit;
		text-decoration: underline;
		text-decoration-color: var(--border-hover);
		text-underline-offset: 3px;
	}
	.link:hover {
		text-decoration-color: currentColor;
	}
	.pagebar {
		display: flex;
		align-items: baseline;
		gap: 10px;
		margin-bottom: 12px;
	}
	.pagebar .toggle {
		margin-left: auto;
	}
	.skeleton {
		height: 320px;
		border-radius: 10px;
		background: var(--bg-subtle);
		animation: pulse 1.5s ease-in-out infinite;
	}
	.notice {
		display: flex;
		gap: 8px;
		align-items: flex-start;
		margin-bottom: 12px;
		padding: 10px 14px;
		border: 1px solid var(--border);
		border-radius: 10px;
		color: var(--text-secondary);
	}

	.work {
		border-top: 1px solid var(--border);
		padding: 14px 0 20px;
	}
	.work.closed {
		opacity: 0.7;
	}
	.title {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		gap: 4px 10px;
		margin: 0;
		font-size: 18px;
		line-height: 26px;
		font-weight: 600;
		overflow-wrap: anywhere;
	}
	.title .key {
		display: inline-flex;
		align-items: center;
		gap: 4px;
		font-family: var(--font-mono);
		font-weight: 500;
		color: var(--text-secondary);
		text-decoration: none;
	}
	.lead {
		display: flex;
		align-items: center;
		gap: 10px;
		margin-top: 6px;
	}
	.lead .who {
		font-weight: 600;
	}

	.card {
		border: 1px solid var(--border);
		border-radius: 10px;
		background: var(--bg-base);
		overflow: hidden;
	}
	.tracks {
		margin-top: 14px;
	}

	/* State chip */
	.chip {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		height: 22px;
		padding: 0 9px;
		border-radius: 999px;
		font-size: 12px;
		line-height: 16px;
		font-weight: 500;
		white-space: nowrap;
		flex: none;
	}
	.chip::before {
		content: '';
		width: 6px;
		height: 6px;
		border-radius: 50%;
		background: currentColor;
	}
	.chip-idle {
		color: var(--text-secondary);
		background: var(--bg-muted);
	}
	.chip-working {
		color: var(--success);
		background: var(--success-subtle);
	}
	.chip-waiting {
		color: var(--info);
		background: var(--info-subtle);
	}
	.chip-needs {
		color: var(--accent);
		background: var(--accent-subtle);
	}

	/* One row per repo: the seven steps under one header, then the status */
	.trk {
		display: grid;
		grid-template-columns: 16px 150px 392px minmax(0, 1fr);
		column-gap: 12px;
		align-items: center;
		width: 100%;
		min-height: 44px;
		padding: 0 16px;
		border: 0;
		background: none;
		text-align: left;
		font: inherit;
		color: inherit;
	}
	.trk.hd {
		min-height: 32px;
		border-bottom: 1px solid var(--border);
	}
	.trk.row {
		cursor: pointer;
	}
	.trk.row:hover,
	.trk.row[aria-expanded='true'] {
		background: var(--bg-subtle);
	}
	.trk.row:focus-visible,
	.fold:focus-visible {
		outline: 2px solid var(--accent);
		outline-offset: -2px;
	}
	.item + .item {
		border-top: 1px solid var(--border);
	}
	.chev {
		display: flex;
		color: var(--text-muted);
		transition: transform 0.12s;
	}
	[aria-expanded='true'] > .chev {
		transform: rotate(90deg);
	}
	.repo {
		font-weight: 600;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.steps {
		display: grid;
		grid-template-columns: repeat(7, 1fr);
		align-items: center;
		justify-items: center;
		height: 100%;
	}
	.steps .none {
		grid-column: 1 / -1;
		justify-self: start;
		padding-left: 14px;
	}
	.status {
		display: flex;
		align-items: center;
		gap: 8px;
		min-width: 0;
	}
	.status .txt {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		min-width: 0;
		color: var(--text-secondary);
	}

	/* A step: the line joins the marks; done and pending stay quiet, only state gets colour */
	.stp {
		position: relative;
		display: flex;
		align-items: center;
		justify-content: center;
		width: 100%;
		height: 44px;
	}
	.stp:not(:nth-child(7))::after {
		content: '';
		position: absolute;
		top: 50%;
		left: calc(50% + 12px);
		right: calc(-50% + 12px);
		border-top: 1px solid var(--border-hover);
	}
	.mk {
		display: flex;
		align-items: center;
		justify-content: center;
		width: 20px;
		height: 20px;
		border-radius: 50%;
	}
	.mk-done {
		color: var(--text-secondary);
	}
	.mk-skipped {
		color: var(--text-muted);
	}
	.mk-pending::before {
		content: '';
		width: 6px;
		height: 6px;
		border-radius: 50%;
		background: var(--text-muted);
		opacity: 0.6;
	}
	.mk-active::before {
		content: '';
		width: 12px;
		height: 12px;
		border-radius: 50%;
		background: var(--success);
	}
	.mk-waiting {
		color: var(--info);
		background: var(--info-subtle);
	}
	.mk-needs {
		background: var(--accent);
		color: var(--bg-base);
		font-size: 12px;
		font-weight: 700;
	}
	@media (prefers-reduced-motion: no-preference) {
		.mk-active {
			animation: beat 1.6s ease-out infinite;
		}
	}
	@keyframes beat {
		0% {
			box-shadow: 0 0 0 0 var(--success-subtle);
		}
		70% {
			box-shadow: 0 0 0 8px transparent;
		}
		100% {
			box-shadow: 0 0 0 0 transparent;
		}
	}

	/* An open row: its request, its reply, and what it hands back */
	.detail {
		display: grid;
		grid-template-columns: 90px minmax(0, 1fr);
		gap: 8px 16px;
		margin: 0;
		padding: 12px 16px 16px 44px;
		background: var(--bg-subtle);
		border-top: 1px solid var(--border);
	}
	.detail dt {
		padding-top: 2px;
	}
	.detail dd {
		margin: 0;
		overflow-wrap: anywhere;
	}
	.detail .text {
		max-width: 100ch;
		margin: 2px 0 0;
		white-space: pre-wrap;
	}
	.detail .intro {
		margin: 0 0 4px;
	}
	.detail ol {
		margin: 0;
		padding-left: 20px;
		list-style: decimal;
	}
	.detail li::marker {
		color: var(--text-secondary);
	}
	.problem {
		display: flex;
		gap: 8px;
		align-items: center;
		padding: 10px 16px;
		border-top: 1px solid var(--border);
		color: var(--text-secondary);
	}

	/* Tickets, folded shut */
	.fold {
		display: flex;
		align-items: center;
		gap: 8px;
		margin-top: 14px;
		padding: 2px 0;
		border: 0;
		background: none;
		font: inherit;
		cursor: pointer;
	}
	.tk {
		margin-top: 8px;
	}
	.tk-group + .tk-group {
		border-top: 1px solid var(--border);
	}
	.tk-repo {
		padding: 10px 16px 2px;
		font-weight: 600;
	}
	.tk-row {
		display: grid;
		grid-template-columns: 90px minmax(0, 1.2fr) 130px minmax(0, 1fr);
		column-gap: 16px;
		padding: 4px 16px;
	}
	.tk-row:last-child {
		padding-bottom: 10px;
	}
	.tk-title {
		overflow-wrap: anywhere;
	}
	.tk-br {
		display: flex;
		flex-direction: column;
		gap: 2px;
		min-width: 0;
	}
	.tk-br > span {
		display: flex;
		flex-wrap: wrap;
		gap: 2px 10px;
		align-items: baseline;
	}
	@keyframes pulse {
		50% {
			opacity: 0.5;
		}
	}
</style>
