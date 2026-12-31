<script lang="ts">
	import { browser } from '$app/environment';
	import { replaceState } from '$app/navigation';
	import { Tabs, DropdownMenu } from 'bits-ui';
	import { onMount, onDestroy, tick, untrack } from 'svelte';
	import { MediaQuery } from 'svelte/reactivity';
	import {
		ArrowLeft,
		ArrowDown,
		MessageCircle,
		Clock,
		Users,
		FileText,
		BarChart3,
		Info,
		X,
		ListTodo,
		ListTree,
		FileEdit,
		RefreshCw,
		Zap,
		TerminalSquare,
		Ticket as TicketIcon,
		Search,
		Activity,
		AlarmClock,
		ChevronDown,
		Ellipsis
	} from 'lucide-svelte';
	import TabsTrigger from '$lib/components/ui/TabsTrigger.svelte';
	import SegmentedControl from '$lib/components/ui/SegmentedControl.svelte';
	import { SessionDetailSkeleton, SkeletonBox, SkeletonText } from '$lib/components/skeleton';
	import EmptyState from '$lib/components/ui/EmptyState.svelte';
	import PageHeader from '$lib/components/layout/PageHeader.svelte';
	import { TimelineRail, ConversationTurns } from '$lib/components/timeline/index';
	import {
		isInterruption,
		type Place,
		type WaitingFor
	} from '$lib/components/timeline/conversation-turns';
	import { setSessionUuid } from '$lib/context/session';
	import SummaryStrip, { type SummaryCell } from './SummaryStrip.svelte';
	import { ToolsChart } from '$lib/components/charts/index';
	import FileActivityTable from '$lib/components/FileActivityTable.svelte';
	import ToolUsageTable from '$lib/components/ToolUsageTable.svelte';
	import { API_BASE } from '$lib/config';
	import SubagentTable from '$lib/components/subagents/SubagentTable.svelte';
	import { TasksTab } from '$lib/components/tasks';
	import { PlanViewer } from '$lib/components/plan';
	import SkillsPanel from '$lib/components/skills/SkillsPanel.svelte';
	import CommandsPanel from '$lib/components/commands/CommandsPanel.svelte';
	import { SessionTicketsSection } from '$lib/components/tickets';
	import SessionShellsSection from '$lib/components/shells/SessionShellsSection.svelte';
	import SessionCronSection from '$lib/components/cron/SessionCronSection.svelte';
	import ConversationHeader from './ConversationHeader.svelte';
	import ConversationOverview from './ConversationOverview.svelte';
	import {
		loadTabResource,
		peekTabResource,
		invalidateTabResource,
		type TabResourceKind,
		type TabResourceResult
	} from './tabData';
	import type {
		ConversationEntity,
		SessionDetail,
		SubagentSessionDetail,
		TimelineEvent,
		FileActivity,
		ToolUsage,
		SkillUsage,
		CommandUsage,
		SubagentSummary,
		ContinuationSessionInfo,
		LiveSessionSummary,
		LiveSessionStatus,
		Task,
		PlanDetail,
		SessionTicketRow
	} from '$lib/api-types';
	import { isSubagentSession, isMainSession } from '$lib/api-types';
	import WorkingLine from '$lib/components/timeline/WorkingLine.svelte';
	import {
		sessionOnlyTools,
		formatTokens,
		formatCost,
		getProjectName,
		getSubagentTypeDisplayName
	} from '$lib/utils';

	interface Props {
		/** The conversation entity (SessionDetail or SubagentSessionDetail) */
		entity: ConversationEntity | null;
		/** Encoded project name for navigation */
		encodedName: string;
		/** Session slug for navigation */
		sessionSlug: string;
		/** Project path for display */
		projectPath?: string;
		/** Live session info (for "starting" sessions) */
		liveSession?: LiveSessionSummary | null;
		/** Whether session is in "starting" state */
		isStarting?: boolean;
		/** Parent session slug (for subagents) */
		parentSessionSlug?: string;
		/** Session UUID (for subagent polling) */
		sessionUuid?: string;
		/** Pre-loaded tools data */
		tools?: ToolUsage[];
		/** Pre-loaded tasks data */
		tasks?: Task[];
		/** Pre-loaded plan data (optional, may be null if no plan exists) */
		plan?: PlanDetail | null;
		/** Pre-loaded tickets linked to this session (Tickets tab seed). */
		tickets?: SessionTicketRow[];
	}

	let {
		entity: initialEntity,
		encodedName,
		sessionSlug,
		projectPath,
		liveSession = null,
		isStarting = false,
		parentSessionSlug,
		sessionUuid,
		tools: initialTools = [],
		tasks: initialTasks = [],
		plan = null,
		tickets = []
	}: Props = $props();

	// Helper functions to compute initial values from props or entity
	function getInitialTools(): ToolUsage[] {
		if (initialTools && initialTools.length > 0) return initialTools;
		if (initialEntity && isMainSession(initialEntity) && initialEntity.tools_used) {
			const sessionTools = initialEntity.tools_used;
			if (Array.isArray(sessionTools)) {
				return sessionTools.map((t: any) => ({
					tool_name: t.tool_name || t.name || 'Unknown',
					count: typeof t.count === 'number' ? t.count : 1,
					by_session: t.by_session
				}));
			}
		}
		return [];
	}

	// Make entity data mutable for live updates - initialize directly from props
	// svelte-ignore state_referenced_locally
	let entityData = $state<ConversationEntity | null>(initialEntity);

	// Derive entity for read access
	const entity = $derived(entityData);

	// Timeline, file activity and subagents load when a tab that shows them opens (#135)
	const TAB_RESOURCE_KINDS: TabResourceKind[] = ['timeline', 'file-activity', 'subagents'];
	let timelineEvents = $state<TimelineEvent[]>([]);
	// What the timeline itself counts; hidden system events are left out.
	let timelineShownCount = $state<number | null>(null);
	const timelineEventCount = $derived(timelineShownCount ?? timelineEvents.length);
	let fileActivities = $state<FileActivity[]>([]);
	let subagentsArray = $state<SubagentSummary[]>([]);
	let tabLoaded = $state<Record<TabResourceKind, boolean>>({
		timeline: false,
		'file-activity': false,
		subagents: false
	});
	// Plain sets: kinds being fetched for the current entity, and loaded kinds the live poll skipped
	let requestedKinds = new Set<TabResourceKind>();
	let staleKinds = new Set<TabResourceKind>();
	let destroyed = false;

	// Mutable state for live updates - initialize from props
	let toolsArray = $state<ToolUsage[]>(getInitialTools());
	// svelte-ignore state_referenced_locally
	let tasksArray = $state<Task[]>(initialTasks);

	// Skills used - derived from entity (not live-updated separately)
	let skillsArray = $derived.by<SkillUsage[]>(() => {
		if (!entityData || !isMainSession(entityData)) return [];
		return entityData.skills_used || [];
	});

	// Commands used - derived from entity
	let commandsArray = $derived.by<CommandUsage[]>(() => {
		if (!entityData || !isMainSession(entityData)) return [];
		return entityData.commands_used || [];
	});

	// Track last tasks fetch time for incremental fetching
	// null means we haven't done the first fetch yet (or need a full refresh)
	let lastTasksFetchTime = $state<string | null>(null);

	// Agent pages of one session share sessionSlug, so the agent id is part of the identity
	function entityIdentity(e: ConversationEntity | null): string {
		return `${sessionSlug}|${e && isSubagentSession(e) ? e.agent_id : ''}`;
	}

	// Plain variable (not $state) to avoid reactive loop when read+written in $effect
	// svelte-ignore state_referenced_locally
	let initializedForSession: string = entityIdentity(initialEntity);

	// Sync state when navigating to a different session (prop identity changes)
	$effect(() => {
		const identity = entityIdentity(initialEntity);
		// Only re-initialize if we navigated to a different session
		if (identity !== initializedForSession) {
			// Stop any existing polling for the previous session
			stopPolling();
			// Reset state for new session
			entityData = initialEntity;
			timelineEvents = [];
			timelineShownCount = null;
			fileActivities = [];
			subagentsArray = [];
			tabLoaded = { timeline: false, 'file-activity': false, subagents: false };
			requestedKinds = new Set();
			staleKinds = new Set();
			place = null;
			shownNotices.clear();
			logOpened = false;
			toolsArray = getInitialTools();
			tasksArray = initialTasks;
			lastTasksFetchTime = null;
			liveStatus = null;
			sessionEnded = false;
			hasAutoEnabledTailing = false;
			isTailing = false;
			initializedForSession = identity;
		}
	});

	/**
	 * Merge new/updated tasks into the existing tasks array.
	 * Uses task.id as the key - updates existing tasks, adds new ones.
	 */
	function mergeTasks(existingTasks: Task[], newTasks: Task[]): Task[] {
		const taskMap = new Map<string, Task>();

		// Add existing tasks to map
		for (const task of existingTasks) {
			taskMap.set(task.id, task);
		}

		// Merge in new/updated tasks
		for (const task of newTasks) {
			taskMap.set(task.id, task);
		}

		// Return sorted by ID (numeric sort for proper ordering)
		return Array.from(taskMap.values()).sort((a, b) => {
			const aNum = parseInt(a.id, 10);
			const bNum = parseInt(b.id, 10);
			if (!isNaN(aNum) && !isNaN(bNum)) {
				return aNum - bNum;
			}
			return a.id.localeCompare(b.id);
		});
	}

	// Live session polling state
	let liveStatus = $state<LiveSessionSummary | null>(null);
	let sessionEnded = $state(false);
	let pollTimeout: ReturnType<typeof setTimeout> | null = null;

	// Race condition guards
	let abortController: AbortController | null = $state(null);
	let isPolling = $state(false);

	// Adaptive polling state
	let lastChangeTime = $state<number>(Date.now());
	let lastPollData = $state<{
		taskCount: number;
		timelineLength: number;
		toolCount: number;
		messageCount: number;
	} | null>(null);

	// Polling interval constants
	const POLL_INTERVAL_ACTIVE = 1000; // 1 second when actively changing
	const POLL_INTERVAL_IDLE = 5000; // 5 seconds when idle
	const IDLE_THRESHOLD = 30000; // 30 seconds to consider idle

	const isCurrentlyLive = $derived(liveStatus !== null && liveStatus.status !== 'ended');

	// Track whether this specific subagent has completed (while parent may still be live)
	const isSubagentCompleted = $derived.by(() => {
		if (!entity || !isSubagentSession(entity) || !liveStatus) return false;
		const agentState = liveStatus.subagents?.[entity.agent_id];
		return !!agentState && agentState.status !== 'running';
	});

	// Timeline tailing state
	let isTailing = $state(false);
	let hasAutoEnabledTailing = $state(false);
	const TAIL_COUNT = 3;
	// The last choice made with the Tail Events button, kept by this browser; on until one is made
	const TAIL_KEY = 'claude-code-karma-tail-events';
	function tailChoice(): boolean {
		try {
			return localStorage.getItem(TAIL_KEY) !== 'false';
		} catch {
			return true;
		}
	}

	// In-conversation search (Cmd+F)
	let conversationSearchQuery = $state('');
	let showConversationSearch = $state(false);
	let searchMatchCount = $state(0);
	let currentSearchMatch = $state(0);

	$effect(() => {
		if (!browser) return;
		if (isCurrentlyLive && !hasAutoEnabledTailing) {
			// Defer state mutation to avoid unsafe_state_mutation during render
			queueMicrotask(() => {
				isTailing = tailChoice();
				hasAutoEnabledTailing = true;
			});
		}
	});

	// Polling watchdog: restart polling if it stopped while session is still live
	$effect(() => {
		if (!browser || !isCurrentlyLive) return;

		// Check every 10 seconds if polling has stopped unexpectedly
		const watchdogInterval = setInterval(() => {
			// If session is live but no poll is scheduled or in progress, restart
			if (isCurrentlyLive && !pollTimeout && !isPolling) {
				console.log('[Polling Watchdog] Restarting stopped polling for live session');
				startPolling();
			}
		}, 10000);

		return () => {
			clearInterval(watchdogInterval);
		};
	});

	function toggleTailing() {
		isTailing = !isTailing;
		try {
			localStorage.setItem(TAIL_KEY, String(isTailing));
		} catch {
			// Storage blocked: the choice holds for this session only
		}
	}

	// Determine the UUID for polling
	const pollUuid = $derived.by(() => {
		if (!entity) return null;
		if (isSubagentSession(entity)) {
			return sessionUuid || null;
		}
		return entity.uuid || null;
	});
	setSessionUuid(() => pollUuid);

	// Poll live session status
	async function pollLiveStatus(signal?: AbortSignal) {
		if (!pollUuid) return;

		try {
			const res = await fetch(`${API_BASE}/live-sessions/${pollUuid}`, { signal });
			if (res.ok) {
				const newStatus: LiveSessionSummary = await res.json();
				const wasLive = isCurrentlyLive;
				liveStatus = newStatus;

				if (wasLive && newStatus.status === 'ended') {
					sessionEnded = true;
					await refreshData();
					stopPolling();
				}
			} else if (res.status === 404) {
				liveStatus = null;
				stopPolling();
			}
		} catch (e) {
			// Ignore AbortError - expected when navigation occurs
			if (e instanceof Error && e.name === 'AbortError') return;
			console.error('Failed to poll live status:', e);
		}
	}

	// Refresh data from API
	async function refreshData(signal?: AbortSignal) {
		if (!entity) return;
		if (isSubagentSession(entity)) {
			await refreshAgentData(signal);
		} else {
			await refreshSessionData(signal);
		}
	}

	async function refreshSessionData(signal?: AbortSignal) {
		if (!entity || isSubagentSession(entity)) return;
		const uuid = entity.uuid;

		// Build tasks URL with optional since parameter for incremental fetching
		const tasksUrl = lastTasksFetchTime
			? `${API_BASE}/sessions/${uuid}/tasks?fresh=1&since=${encodeURIComponent(lastTasksFetchTime)}`
			: `${API_BASE}/sessions/${uuid}/tasks?fresh=1`;

		// Record fetch time before making the request
		const fetchStartTime = new Date().toISOString();

		const heavyKinds = pollTabResourceKinds(uuid);

		try {
			const [sessionRes, toolsRes, tasksRes, heavyResults] = await Promise.all([
				fetch(`${API_BASE}/sessions/${uuid}?fresh=1`, { signal }),
				fetch(`${API_BASE}/sessions/${uuid}/tools?fresh=1`, { signal }),
				fetch(tasksUrl, { signal }),
				Promise.all(heavyKinds.map((kind) => refreshTabResource(uuid, kind, signal)))
			]);

			applyPolledTabResources(heavyResults);
			if (!sessionRes.ok) return;

			const sessionDetail = await sessionRes.json();
			const toolsData = toolsRes.ok ? await toolsRes.json() : [];
			const fetchedTasks: Task[] = tasksRes.ok ? await tasksRes.json() : [];

			const tools_used = toolsData.map((t: any) => ({
				tool_name: t.tool_name,
				count: t.count,
				by_session: t.by_session
			}));

			entityData = {
				...sessionDetail,
				project_path: projectPath,
				tools_used
			};
			toolsArray = tools_used;

			// Use incremental merging for tasks if we have a lastTasksFetchTime,
			// otherwise replace the entire array (first fetch)
			if (lastTasksFetchTime && fetchedTasks.length > 0) {
				// Merge new/updated tasks into existing array
				tasksArray = mergeTasks(tasksArray, fetchedTasks);
			} else if (!lastTasksFetchTime) {
				// First fetch - replace entire array
				tasksArray = fetchedTasks;
			}
			// If lastTasksFetchTime is set but fetchedTasks is empty, keep existing tasks

			// Update lastTasksFetchTime for next incremental fetch
			lastTasksFetchTime = fetchStartTime;
		} catch (e) {
			// Ignore AbortError - expected when navigation occurs
			if (e instanceof Error && e.name === 'AbortError') return;
			console.error('Failed to refresh session data:', e);
		}
	}

	async function refreshAgentData(signal?: AbortSignal) {
		if (!entity || !isSubagentSession(entity) || !sessionUuid) return;
		const agentId = entity.agent_id;

		// Build tasks URL with optional since parameter for incremental fetching
		const baseTasksUrl = `${API_BASE}/agents/${encodedName}/${sessionUuid}/agents/${agentId}/tasks`;
		const tasksUrl = lastTasksFetchTime
			? `${baseTasksUrl}?fresh=1&since=${encodeURIComponent(lastTasksFetchTime)}`
			: `${baseTasksUrl}?fresh=1`;

		// Record fetch time before making the request
		const fetchStartTime = new Date().toISOString();

		const key = `${sessionUuid}/agents/${agentId}`;
		const heavyKinds = pollTabResourceKinds(key);

		try {
			const [agentRes, toolsRes, tasksRes, heavyResults] = await Promise.all([
				fetch(
					`${API_BASE}/agents/${encodedName}/${sessionUuid}/agents/${agentId}?fresh=1`,
					{ signal }
				),
				fetch(
					`${API_BASE}/agents/${encodedName}/${sessionUuid}/agents/${agentId}/tools?fresh=1`,
					{ signal }
				),
				fetch(tasksUrl, { signal }),
				Promise.all(heavyKinds.map((kind) => refreshTabResource(key, kind, signal)))
			]);

			applyPolledTabResources(heavyResults);
			if (!agentRes.ok) return;

			const agentDetail = await agentRes.json();
			const toolsData = toolsRes.ok ? await toolsRes.json() : [];
			const fetchedTasks: Task[] = tasksRes.ok ? await tasksRes.json() : [];

			entityData = agentDetail;
			toolsArray = toolsData.map((t: any) => ({
				tool_name: t.tool_name,
				count: t.count
			}));

			// Use incremental merging for tasks if we have a lastTasksFetchTime,
			// otherwise replace the entire array (first fetch)
			if (lastTasksFetchTime && fetchedTasks.length > 0) {
				// Merge new/updated tasks into existing array
				tasksArray = mergeTasks(tasksArray, fetchedTasks);
			} else if (!lastTasksFetchTime) {
				// First fetch - replace entire array
				tasksArray = fetchedTasks;
			}
			// If lastTasksFetchTime is set but fetchedTasks is empty, keep existing tasks

			// Update lastTasksFetchTime for next incremental fetch
			lastTasksFetchTime = fetchStartTime;
		} catch (e) {
			// Ignore AbortError - expected when navigation occurs
			if (e instanceof Error && e.name === 'AbortError') return;
			console.error('Failed to refresh agent data:', e);
		}
	}

	// Compute current poll data for change detection
	function getCurrentPollData() {
		return {
			taskCount: tasksArray.length,
			timelineLength: timelineEvents.length,
			toolCount: toolsArray.reduce((sum, t) => sum + t.count, 0),
			// The timeline is only polled while its tab is open, so message count carries the signal
			messageCount: entityData?.message_count ?? 0
		};
	}

	// Detect if data changed since last poll
	function detectChanges(): boolean {
		const currentData = getCurrentPollData();

		if (!lastPollData) {
			lastPollData = currentData;
			return true; // First poll, consider it a change
		}

		const hasChanged =
			currentData.taskCount !== lastPollData.taskCount ||
			currentData.timelineLength !== lastPollData.timelineLength ||
			currentData.toolCount !== lastPollData.toolCount ||
			currentData.messageCount !== lastPollData.messageCount;

		lastPollData = currentData;
		return hasChanged;
	}

	// Calculate adaptive polling interval
	function getPollingInterval(): number {
		const now = Date.now();
		const timeSinceLastChange = now - lastChangeTime;

		if (isSubagentCompleted || timeSinceLastChange >= IDLE_THRESHOLD) {
			return POLL_INTERVAL_IDLE;
		}
		return POLL_INTERVAL_ACTIVE;
	}

	// Schedule next poll with adaptive timing
	function scheduleNextPoll() {
		if (pollTimeout || isPolling) return; // Already scheduled or poll in progress

		const interval = getPollingInterval();
		pollTimeout = setTimeout(async () => {
			pollTimeout = null;

			// Guard against concurrent polls
			if (isPolling) return;
			isPolling = true;

			// Create new abort controller for this poll cycle
			abortController = new AbortController();
			const signal = abortController.signal;

			// Track whether we should continue polling after this cycle
			let shouldContinuePolling = false;

			try {
				await pollLiveStatus(signal);
				if (isCurrentlyLive && !signal.aborted) {
					// Skip data refresh if this specific subagent has completed
					// (parent session is still live, but this agent is done)
					if (!isSubagentCompleted) {
						await refreshData(signal);

						// Check for changes and update lastChangeTime (only if not aborted)
						if (!signal.aborted && detectChanges()) {
							lastChangeTime = Date.now();
						}
					}

					// Mark that we should continue polling if still live and not aborted
					if (!signal.aborted && isCurrentlyLive) {
						shouldContinuePolling = true;
					}
				}
			} finally {
				// Reset polling flag FIRST
				isPolling = false;

				// Schedule next poll AFTER isPolling is reset (fixes the guard check)
				if (shouldContinuePolling) {
					scheduleNextPoll();
				}
			}
		}, interval);
	}

	function startPolling() {
		if (pollTimeout) return;
		// Initialize poll data for change detection
		lastPollData = getCurrentPollData();
		lastChangeTime = Date.now();
		scheduleNextPoll();
	}

	function stopPolling() {
		if (pollTimeout) {
			clearTimeout(pollTimeout);
			pollTimeout = null;
		}
		if (abortController) {
			abortController.abort();
			abortController = null;
		}
		isPolling = false;
	}

	interface TabDef {
		value: string;
		label: string;
		icon: any;
		badge?: string;
		// Primary tabs sit in the bar when they fit; the rest go in the More menu
		primary: boolean;
	}

	// The tools whose calls the API lists as file activity (FILE_TOOL_MAPPINGS in api/config.py),
	// but for Glob and LS: Claude Code's calls of those name no path that it reads
	const FILE_TOOLS = new Set('Read Write Edit StrReplace Delete Grep SemanticSearch'.split(' '));
	// Known from the tool counts, so an empty Files tab is out of the bar before it is ever loaded
	const hasFiles = $derived(
		fileActivities.length > 0 ||
			toolsArray.some((t) => FILE_TOOLS.has(t.tool_name)) ||
			Object.keys(entity?.tools_used ?? {}).some((name) => FILE_TOOLS.has(name))
	);

	let tabDefs = $derived.by<TabDef[]>(() => {
		const doneTasks = tasksArray.filter((t) => t.status === 'completed').length;
		const defs: TabDef[] = [
			{ value: 'overview', label: 'Overview', icon: Info, primary: true },
			{ value: 'timeline', label: 'Conversation', icon: MessageCircle, primary: true },
			{ value: 'log', label: 'Event log', icon: ListTree, primary: true },
			{
				value: 'tasks',
				label: 'Tasks',
				icon: ListTodo,
				badge: tasksArray.length ? `${doneTasks}/${tasksArray.length}` : undefined,
				primary: tasksArray.length > 0
			}
		];
		if (plan) defs.push({ value: 'plan', label: 'Plan', icon: FileEdit, primary: true });
		defs.push({ value: 'files', label: 'Files', icon: FileText, primary: hasFiles });
		if (entity && isMainSession(entity)) {
			const subagents = entity.subagent_count || 0;
			defs.push({
				value: 'agents',
				label: 'Subagents',
				icon: Users,
				badge: subagents ? String(subagents) : undefined,
				primary: subagents > 0
			});
			if (skillsArray.length > 0) {
				defs.push({
					value: 'skills',
					label: 'Skills',
					icon: Zap,
					badge: String(skillsArray.length),
					primary: false
				});
			}
			if (commandsArray.length > 0) {
				defs.push({
					value: 'commands',
					label: 'Commands',
					icon: TerminalSquare,
					badge: String(commandsArray.length),
					primary: false
				});
			}
			defs.push({
				value: 'tickets',
				label: 'Tickets',
				icon: TicketIcon,
				badge: tickets.length ? String(tickets.length) : undefined,
				primary: tickets.length > 0
			});
			defs.push({ value: 'shells', label: 'Shells', icon: Activity, primary: false });
			defs.push({ value: 'cron', label: 'Cron', icon: AlarmClock, primary: false });
		}
		defs.push({ value: 'analytics', label: 'Analytics', icon: BarChart3, primary: true });
		return defs;
	});
	let validTabs = $derived(tabDefs.map((t) => t.value));
	// The Event log was a view of the Conversation tab; links from then still open it
	function tabIn(params: URLSearchParams): string | null {
		const tab = params.get('tab');
		return tab === 'timeline' && params.get('view') === 'log' ? 'log' : tab;
	}
	// First to stay in the bar as it narrows; a cut-off tab is never shown
	const BAR_PRIORITY = 'overview timeline log agents files analytics tasks plan tickets'.split(
		' '
	);
	const phoneUp = new MediaQuery('min-width: 390px', true);
	const smUp = new MediaQuery('min-width: 640px', true);
	const mdUp = new MediaQuery('min-width: 768px', true);
	const lgUp = new MediaQuery('min-width: 1024px', true);
	const xlUp = new MediaQuery('min-width: 1280px', true);
	let barSlots = $derived(
		xlUp.current ? 8 : lgUp.current ? 6 : mdUp.current ? 4 : phoneUp.current ? 2 : 1
	);
	let barTabs = $derived(
		BAR_PRIORITY.filter((v) => tabDefs.some((t) => t.value === v && t.primary)).slice(
			0,
			barSlots
		)
	);
	// The same steps in CSS, for the server's HTML: it cannot know the width
	const BAR_HIDDEN_BELOW = [
		'',
		'max-[390px]:hidden',
		'max-md:hidden',
		'max-md:hidden',
		'max-lg:hidden',
		'max-lg:hidden',
		'max-xl:hidden',
		'max-xl:hidden'
	];
	let primaryTabs = $derived(tabDefs.filter((t) => barTabs.includes(t.value)));
	let secondaryTabs = $derived(tabDefs.filter((t) => !barTabs.includes(t.value)));
	let activeTab = $state('overview');
	// Heights in px: the page's own top bar, and the tab bar with 8px above and below it
	const TOP_BAR = 56;
	const TAB_BAR = 62;
	let logOpened = $state(false);
	$effect(() => {
		if (activeTab === 'log' && !logOpened) logOpened = true;
	});
	// While another tab is open the kept log gets no new events, so a poll does not redraw it
	let logSeen: TimelineEvent[] = [];
	const logEvents = $derived(activeTab === 'log' ? (logSeen = timelineEvents) : logSeen);

	let tabBarEl = $state<HTMLElement | null>(null);
	// The tabs share the page's scroll, so one opened from the pinned bar would start midway.
	// Conversation is left out: it goes back to the reader's place by itself
	async function toTabStart(tab: string) {
		if (tab === 'timeline') return;
		await tick();
		const above = (tabBarEl?.parentElement?.getBoundingClientRect().top ?? 0) - TOP_BAR;
		if (tabBarEl && above < 0) window.scrollBy({ top: above, behavior: 'instant' });
	}
	function openTab(tab: string) {
		activeTab = tab;
		toTabStart(tab);
	}
	// Analytics tab: 'own' is the session's own work, 'total' adds every subagent
	let analyticsScope = $state<'own' | 'total'>('own');
	// An event the Overview asked the conversation to scroll to, by its timestamp
	let focusAt = $state<string | null>(null);
	// Where the reader is in the conversation, when not at the newest turn; held here so it
	// outlives the view switch, and written to the URL so Back and reload return to it
	let place = $state<Place | null>(null);
	// Held here so a notice outlives the view switch too
	const shownNotices = new Set<string>();
	const placeKey = () => `karma:turn:${window.location.pathname}`;
	// The URL names the turn; how far into it stays with this browser tab
	function placeFrom(params: URLSearchParams): Place | null {
		const id = params.get('turn');
		if (!id) return null;
		try {
			const kept = JSON.parse(sessionStorage.getItem(placeKey()) ?? 'null') as Place | null;
			if (kept?.id === id) return kept;
		} catch {
			// Storage blocked or garbled: the top of the turn will do
		}
		return { id, offset: 0 };
	}
	// The live record can miss an interruption and go on as `idle`; the transcript has it
	const interrupted = $derived.by(() => {
		const last = timelineEvents.at(-1);
		return !!last && isInterruption(last);
	});
	// Claude is still on the newest turn; `idle` is a turn that has been quiet for 30 seconds
	const turnRunning = $derived.by(() => {
		if (!entity || !liveStatus || liveStatus.status === 'ended' || interrupted) return false;
		if (!isSubagentSession(entity)) {
			return ['starting', 'active', 'idle', 'waiting'].includes(liveStatus.status);
		}
		// Only a listed agent is known to run; the parent often goes on after it
		return liveStatus.subagents?.[entity.agent_id]?.status === 'running';
	});
	// A subagent page polls its parent's status, which says nothing about this agent
	const waitingFor = $derived<WaitingFor | null>(
		entity && isMainSession(entity) && liveStatus?.status === 'waiting'
			? (liveStatus.waiting_for ?? 'unknown')
			: null
	);
	const scopeOptions = [
		{ value: 'own', label: 'This session' },
		{ value: 'total', label: 'With subagents' }
	];
	let tabsReady = $state(true); // Initialize to true for SSR rendering
	let isMounted = $state(false); // Track if component is mounted (router ready)
	let activeSecondary = $derived(secondaryTabs.find((t) => t.value === activeTab) ?? null);
	let tabListEl = $state<HTMLElement | null>(null);

	// The bar scrolls sideways on narrow screens; keep the active tab in view
	$effect(() => {
		const list = tabListEl;
		void activeTab;
		if (!list || list.scrollWidth <= list.clientWidth) return;
		const trigger = list.querySelector<HTMLElement>('[role="tab"][data-state="active"]');
		if (!trigger) return;
		const lr = list.getBoundingClientRect();
		const tr = trigger.getBoundingClientRect();
		if (tr.left < lr.left) list.scrollLeft -= lr.left - tr.left + 8;
		else if (tr.right > lr.right) list.scrollLeft += tr.right - lr.right + 8;
	});

	// Only the open tab takes keyboard focus; when it is in the More menu, the first tab does
	$effect(() => {
		const list = tabListEl;
		const firstIsOpen = primaryTabs[0]?.value === activeTab;
		const inMore = activeSecondary !== null;
		tick().then(() => {
			const first = list?.querySelector<HTMLElement>('[role="tab"]');
			if (first && !firstIsOpen) first.tabIndex = inMore ? 0 : -1;
		});
	});

	const tabLabel = (value: string) => tabDefs.find((t) => t.value === value)?.label;

	const isMainEntity = $derived(!!entity && isMainSession(entity));

	// Cache key for the heavy tab data: the session uuid, or session/agents/agent for an agent page
	const resourceKey = $derived.by<string | null>(() => {
		if (!entity) return null;
		if (isSubagentSession(entity)) {
			return sessionUuid ? `${sessionUuid}/agents/${entity.agent_id}` : null;
		}
		return entity.uuid || null;
	});

	function tabResourceUrl(kind: TabResourceKind, fresh: boolean): string | null {
		if (!entity) return null;
		const query = fresh ? '?fresh=1' : '';
		if (isSubagentSession(entity)) {
			if (!sessionUuid || kind === 'subagents') return null;
			return `${API_BASE}/agents/${encodedName}/${sessionUuid}/agents/${entity.agent_id}/${kind}${query}`;
		}
		return `${API_BASE}/sessions/${entity.uuid}/${kind}${query}`;
	}

	function tabResourceKinds(tab: string): TabResourceKind[] {
		if (tab === 'timeline' || tab === 'log') return ['timeline'];
		if (tab === 'files')
			return isMainEntity ? ['file-activity', 'subagents'] : ['file-activity'];
		if (tab === 'agents' && isMainEntity) return ['subagents'];
		return [];
	}

	function applyTabResource(kind: TabResourceKind, data: unknown) {
		const list = Array.isArray(data) ? data : [];
		if (kind === 'timeline') timelineEvents = list as TimelineEvent[];
		else if (kind === 'file-activity') fileActivities = list as FileActivity[];
		else subagentsArray = list as SubagentSummary[];
		tabLoaded[kind] = true;
	}

	function isAbortError(e: unknown): boolean {
		return e instanceof Error && e.name === 'AbortError';
	}

	// First open loads (skeleton until then); reopening a kind the live poll skipped refreshes it in place
	function ensureTabResource(kind: TabResourceKind) {
		const key = resourceKey;
		if (!key || requestedKinds.has(kind)) return;
		const stale = staleKinds.has(kind);
		if (tabLoaded[kind] && !stale) return;
		if (!tabLoaded[kind]) {
			const cached = peekTabResource<unknown>(key, kind);
			if (cached !== undefined) {
				applyTabResource(kind, cached);
				return;
			}
		}
		const url = tabResourceUrl(kind, isCurrentlyLive);
		if (!url) return;
		if (stale) invalidateTabResource(key, kind);
		requestedKinds.add(kind);
		loadTabResource<unknown>(key, kind, url)
			.then((res) => {
				if (res.uuid !== resourceKey) return;
				requestedKinds.delete(kind);
				staleKinds.delete(kind);
				applyTabResource(kind, res.data);
			})
			.catch((e) => {
				if (key !== resourceKey) return;
				requestedKinds.delete(kind);
				// Joined a poll request that navigation aborted: ask again on our own
				if (isAbortError(e)) {
					if (!destroyed) ensureTabResource(kind);
					return;
				}
				console.error(`Failed to load ${kind}:`, e);
				// Show the empty state like the old server fallback, and retry on the next open
				if (!tabLoaded[kind]) applyTabResource(kind, []);
				staleKinds.add(kind);
			});
	}

	$effect(() => {
		if (!browser || !resourceKey) return;
		const kinds = tabResourceKinds(activeTab);
		untrack(() => kinds.forEach(ensureTabResource));
	});

	// Live poll: refresh the open tab's heavy data; drop the rest so it refetches on reopen
	function pollTabResourceKinds(key: string): TabResourceKind[] {
		const active = tabResourceKinds(activeTab);
		const kinds: TabResourceKind[] = [];
		for (const kind of TAB_RESOURCE_KINDS) {
			if (active.includes(kind)) {
				if (tabLoaded[kind] && !requestedKinds.has(kind)) kinds.push(kind);
			} else {
				invalidateTabResource(key, kind);
				if (tabLoaded[kind]) staleKinds.add(kind);
			}
		}
		return kinds;
	}

	async function refreshTabResource(
		key: string,
		kind: TabResourceKind,
		signal?: AbortSignal
	): Promise<TabResourceResult<unknown> | null> {
		const url = tabResourceUrl(kind, true);
		if (!url) return null;
		invalidateTabResource(key, kind);
		try {
			return await loadTabResource<unknown>(key, kind, url, (u) => fetch(u, { signal }));
		} catch (e) {
			if (!isAbortError(e)) console.error(`Failed to refresh ${kind}:`, e);
			return null;
		}
	}

	function applyPolledTabResources(results: (TabResourceResult<unknown> | null)[]) {
		for (const res of results) {
			if (res && res.uuid === resourceKey) {
				staleKinds.delete(res.kind);
				applyTabResource(res.kind, res.data);
			}
		}
	}

	// Continuation session linking state (sessions only)
	let continuationSession = $state<ContinuationSessionInfo | null>(null);
	let continuationLoading = $state(false);
	let continuationError = $state<string | null>(null);

	// Fetch continuation session info for continuation marker sessions
	$effect(() => {
		if (!browser) return;

		// Skip if entity doesn't need continuation info
		if (!entity || isSubagentSession(entity) || !entity.is_continuation_marker) {
			// Only reset if there's something to reset, and defer to avoid unsafe mutation
			if (continuationSession !== null || continuationError !== null) {
				queueMicrotask(() => {
					continuationSession = null;
					continuationError = null;
				});
			}
			return;
		}

		// Capture values we need for the async operation
		const currentEntity = entity;
		const leafUuids = currentEntity.project_context_leaf_uuids;
		const entityUuid = currentEntity.uuid;

		// Defer all state mutations to avoid unsafe mutation during render
		queueMicrotask(() => {
			continuationLoading = true;
			continuationError = null;
		});

		if (leafUuids && leafUuids.length > 0) {
			const messageUuid = leafUuids[0];
			fetch(`${API_BASE}/sessions/by-message/${messageUuid}`)
				.then((res) => {
					if (!res.ok) throw new Error('not_found');
					return res.json();
				})
				.then((data: ContinuationSessionInfo) => {
					continuationSession = data;
					continuationLoading = false;
				})
				.catch(() => {
					fetchBySlugFallback();
				});
		} else {
			fetchBySlugFallback();
		}

		function fetchBySlugFallback() {
			fetch(`${API_BASE}/sessions/continuation/${entityUuid}`)
				.then((res) => {
					if (!res.ok) throw new Error('Could not find continuation session');
					return res.json();
				})
				.then((data: ContinuationSessionInfo) => {
					continuationSession = data;
					continuationLoading = false;
				})
				.catch((err) => {
					continuationSession = null;
					continuationError = err.message;
					continuationLoading = false;
				});
		}
	});

	onMount(() => {
		// Mark as mounted (router is now ready)
		isMounted = true;

		// Read tab from URL on mount (client-side only)
		const params = new URLSearchParams(window.location.search);
		const tabParam = tabIn(params);
		if (tabParam && validTabs.includes(tabParam)) {
			activeTab = tabParam;
		}
		analyticsScope = params.get('scope') === 'total' ? 'total' : 'own';
		place = placeFrom(params);

		const handlePopState = () => {
			const params = new URLSearchParams(window.location.search);
			const tabParam = tabIn(params);
			if (tabParam && validTabs.includes(tabParam)) {
				activeTab = tabParam;
			} else {
				activeTab = 'overview';
			}
			analyticsScope = params.get('scope') === 'total' ? 'total' : 'own';
			place = placeFrom(params);
		};

		function handleKeydown(e: KeyboardEvent) {
			// The conversation is all on the page, so the browser's own find works there
			const reading = activeTab === 'timeline';
			if ((e.metaKey || e.ctrlKey) && e.key === 'f' && !reading) {
				e.preventDefault();
				showConversationSearch = true;
			}
			if (e.key === 'Escape' && showConversationSearch) {
				showConversationSearch = false;
				conversationSearchQuery = '';
			}
		}
		window.addEventListener('keydown', handleKeydown);

		window.addEventListener('popstate', handlePopState);

		(async () => {
			if (pollUuid) {
				await pollLiveStatus();
				if (isCurrentlyLive) {
					startPolling();
				}
			}
		})();

		return () => {
			window.removeEventListener('keydown', handleKeydown);
			window.removeEventListener('popstate', handlePopState);
		};
	});

	onDestroy(() => {
		destroyed = true;
		stopPolling();
	});

	// Sync activeTab changes to URL (only after mounted)
	$effect(() => {
		if (!browser || !tabsReady || !isMounted) return;

		// Capture activeTab (and analyticsScope below) to track only these dependencies (not $page.state)
		const tab = activeTab;

		const url = new URL(window.location.href);

		if (tab === 'overview') {
			url.searchParams.delete('tab');
		} else {
			url.searchParams.set('tab', tab);
		}

		if (tab === 'analytics' && analyticsScope === 'total' && canShowTotal) {
			url.searchParams.set('scope', 'total');
		} else {
			url.searchParams.delete('scope');
		}

		// Only in links from before the Event log had its own tab
		url.searchParams.delete('view');

		// The Event log keeps it as well: coming back from there returns to the same line
		if ((tab === 'timeline' || tab === 'log') && place) {
			url.searchParams.set('turn', place.id);
			try {
				sessionStorage.setItem(placeKey(), JSON.stringify(place));
			} catch {
				// Storage blocked: a reload lands at the top of the turn
			}
		} else {
			url.searchParams.delete('turn');
		}

		try {
			replaceState(url.toString(), {});
		} catch {
			// Router may not be initialized yet during hydration
		}
	});

	// Derived values
	let totalToolCalls = $derived(toolsArray.reduce((acc, t) => acc + t.count, 0));

	// Total scope only applies to main sessions that spawned subagents
	let subagentCount = $derived(entity && isMainSession(entity) ? entity.subagent_count : 0);
	let canShowTotal = $derived(subagentCount > 0);
	let showTotal = $derived(canShowTotal && analyticsScope === 'total');

	// Overview counts subagent tool calls; the Analytics tab defaults to the session's own work
	let analyticsTools = $derived(
		(entity && isSubagentSession(entity)) || showTotal
			? toolsArray
			: sessionOnlyTools(toolsArray)
	);
	let analyticsToolCalls = $derived(analyticsTools.reduce((acc, t) => acc + t.count, 0));
	let analyticsToolsRecord = $derived.by<Record<string, number>>(() => {
		return Object.fromEntries(analyticsTools.map((t) => [t.tool_name, t.count]));
	});
	// Analytics summary: own work by default, plus all subagents in Total scope; duration is in the header
	let analyticsCells = $derived.by<SummaryCell[]>(() => {
		if (!entity) return [];
		const isAgent = isSubagentSession(entity);
		const sub = showTotal && isMainSession(entity) ? entity : null;
		const tokenIn = (entity.total_input_tokens || 0) + (sub?.subagent_input_tokens || 0);
		const tokenOut = (entity.total_output_tokens || 0) + (sub?.subagent_output_tokens || 0);
		const cacheReads = (entity.cache_read_tokens || 0) + (sub?.subagent_cache_read_tokens || 0);
		const ownCost = entity.total_cost || 0;
		const subagentCost = isMainSession(entity) ? entity.subagent_cost || 0 : 0;
		// Recompute from summed counts; averaging per-agent rates would be wrong
		const cacheHitRate = sub
			? cacheReads / (tokenIn + cacheReads || 1)
			: entity.cache_hit_rate || 0;
		const toolsCount = isAgent
			? Object.keys(entity.tools_used || {}).length
			: analyticsTools.length;

		// Says what subagents add in own scope, so this reconciles with the list cards' total
		let costSub = 'API pricing';
		if (sub) costSub = `main ${formatCost(ownCost)} · subagents ${formatCost(subagentCost)}`;
		else if (canShowTotal && subagentCost > 0)
			costSub = `subagents add ${formatCost(subagentCost)} (${formatCost(ownCost + subagentCost)} in all)`;

		return [
			{
				label: 'Est. cost',
				value: formatCost(sub ? ownCost + subagentCost : ownCost),
				sub: costSub,
				title: costSub
			},
			{
				label: 'Tokens',
				value: formatTokens(tokenIn + tokenOut),
				sub: `${formatTokens(tokenIn)} in · ${formatTokens(tokenOut)} out`,
				title: 'Input and output tokens; cache reads are counted on their own'
			},
			{
				label: 'Cache reads',
				value: cacheReads > 0 ? formatTokens(cacheReads) : '0',
				sub: `${(cacheHitRate * 100).toFixed(1)}% of input from cache`
			},
			{
				label: 'Distinct tools',
				value: String(toolsCount),
				sub: `${analyticsToolCalls} ${analyticsToolCalls === 1 ? 'call' : 'calls'}`
			}
		];
	});

	// Determine entity label for descriptions
	let entityLabel = $derived(entity && isSubagentSession(entity) ? 'agent' : 'session');

	// Current agent ID for hiding "current agent" badges in agent views
	// When viewing an agent's timeline, we don't need to show badges for that agent's own events
	let currentAgentId = $derived.by<string | null>(() => {
		if (!entity) return null;
		if (isSubagentSession(entity)) {
			return entity.agent_id;
		}
		return null;
	});

	// Map of agent_id -> subagent_type for color lookup in file activity table
	let subagentTypes = $derived.by<Record<string, string | null>>(() => {
		if (!isMainEntity) return {};
		return Object.fromEntries(subagentsArray.map((a) => [a.agent_id, a.subagent_type]));
	});

	// Map of agent_id -> name and colour, so file activity names agents like the other tabs do
	let subagentIdentities = $derived.by(() => {
		if (!isMainEntity) return {};
		return Object.fromEntries(
			subagentsArray.map((a) => [a.agent_id, { name: a.name, color: a.color }])
		);
	});
</script>

{#snippet tabSkeleton(label: string)}
	<div class="space-y-3" role="status" aria-busy="true" aria-label={label}>
		{#each Array(4) as _, i (i)}
			<div
				class="flex gap-4 p-4 bg-[var(--bg-base)] border border-[var(--border)] rounded-lg"
			>
				<SkeletonBox width="32px" height="32px" rounded="md" />
				<div class="flex-1">
					<SkeletonText width="200px" size="sm" class="mb-2" />
					<SkeletonText lines={2} size="xs" />
				</div>
			</div>
		{/each}
	</div>
{/snippet}

<div class="space-y-6">
	{#if isStarting && liveSession}
		<!-- Starting Session Placeholder -->
		<PageHeader
			title={liveSession.session_id.slice(0, 8)}
			breadcrumbs={[
				{ label: 'Dashboard', href: '/' },
				{ label: 'Projects', href: '/projects' },
				{
					label: getProjectName(liveSession.cwd || ''),
					href: `/projects/${encodedName}`
				},
				{ label: liveSession.session_id.slice(0, 8) }
			]}
			subtitle="Session Starting"
			class="mb-0"
		/>

		<div
			class="flex flex-col items-center justify-center py-16 px-4 text-center rounded-lg border border-dashed border-[var(--nav-purple)]/40 bg-[var(--nav-purple-subtle)]"
		>
			<div class="p-4 rounded-full bg-[var(--nav-purple)]/10 mb-4">
				<MessageCircle size={48} strokeWidth={1.5} class="text-[var(--nav-purple)]" />
			</div>
			<h3 class="text-lg font-medium text-[var(--text-primary)] mb-2">
				Waiting for First Message
			</h3>
			<p class="text-sm text-[var(--text-secondary)] max-w-md mb-6">
				This session has started but hasn't received its first prompt yet. Send your first
				message to Claude to view the session details.
			</p>

			<div
				class="flex items-center gap-2 px-3 py-1.5 rounded-full bg-[var(--nav-purple)]/10 border border-[var(--nav-purple)]/30"
			>
				<span class="w-2 h-2 rounded-full bg-[var(--nav-purple)] animate-pulse"></span>
				<span class="text-xs font-medium text-[var(--nav-purple)]">Starting</span>
			</div>

			<a
				href="/projects/{encodedName}"
				class="
					mt-6 inline-flex items-center gap-2
					px-4 py-2
					text-sm font-medium
					rounded-md border
					bg-[var(--bg-muted)] border-[var(--border)] text-[var(--text-secondary)]
					hover:bg-[var(--bg-subtle)] hover:border-[var(--border-hover)]
					transition-colors
				"
			>
				<ArrowLeft size={16} strokeWidth={2} />
				Back to Project
			</a>
		</div>
	{:else if entity}
		<!-- Header -->
		<ConversationHeader
			{entity}
			{encodedName}
			{sessionSlug}
			{projectPath}
			{parentSessionSlug}
			{liveStatus}
			onJumpTo={(at) => {
				activeTab = 'timeline';
				focusAt = at;
			}}
		/>

		<!-- Tabs -->
		{#if tabsReady}
			<!-- --pinned: the top bar and this one, for what sticks or lands below them -->
			<Tabs.Root
				bind:value={activeTab}
				onValueChange={toTabStart}
				class="space-y-6"
				style="--pinned: {TOP_BAR + TAB_BAR}px"
			>
				<div
					bind:this={tabBarEl}
					data-tab-bar
					class="sticky z-30 -mt-2 mb-4 pt-2 bg-[var(--bg-base)]"
					style="top: {TOP_BAR}px; height: {TAB_BAR}px"
				>
					<div
						class="flex items-center gap-1 p-1 bg-[var(--bg-subtle)] rounded-lg w-fit mx-auto border border-[var(--border)] max-w-full"
					>
						<Tabs.List
							bind:ref={tabListEl}
							class="flex items-center gap-1 min-w-0 overflow-x-auto"
						>
							{#each primaryTabs as tab (tab.value)}
								<TabsTrigger
									value={tab.value}
									icon={smUp.current ? tab.icon : undefined}
									class="max-sm:px-3 {BAR_HIDDEN_BELOW[
										barTabs.indexOf(tab.value)
									]}"
								>
									{tab.label}
									{#if tab.badge}
										<span class="text-xs font-mono text-[var(--text-muted)]"
											>{tab.badge}</span
										>
									{/if}
								</TabsTrigger>
							{/each}
						</Tabs.List>
						{#if secondaryTabs.length > 0}
							<DropdownMenu.Root>
								<DropdownMenu.Trigger
									class="
									px-3 py-2 text-sm font-medium rounded-md shrink-0 whitespace-nowrap
									flex items-center gap-2 transition-all duration-200 ease-out
									focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)] focus-visible:ring-offset-2 focus-visible:ring-offset-[var(--bg-base)]
									{activeSecondary
										? 'bg-[var(--bg-base)] text-[var(--text-primary)] shadow-sm'
										: 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'}
								"
									aria-label={activeSecondary
										? `${activeSecondary.label}, more tabs`
										: 'More tabs'}
								>
									{#if activeSecondary}
										<activeSecondary.icon
											size={16}
											strokeWidth={2}
											class="max-sm:hidden"
										/>
										{activeSecondary.label}
									{:else}
										<Ellipsis size={16} strokeWidth={2} class="max-sm:hidden" />
										More
									{/if}
									<ChevronDown
										size={14}
										strokeWidth={2}
										class="text-[var(--text-muted)]"
									/>
								</DropdownMenu.Trigger>
								<DropdownMenu.Portal>
									<DropdownMenu.Content
										align="end"
										sideOffset={6}
										class="z-50 min-w-[200px] rounded-lg border border-[var(--border)] bg-[var(--bg-base)] p-1 shadow-lg"
									>
										{#each secondaryTabs as tab (tab.value)}
											<DropdownMenu.Item
												onSelect={() => openTab(tab.value)}
												class="
												flex items-center gap-2 px-3 py-2 text-sm rounded-md cursor-pointer select-none outline-none
												data-highlighted:bg-[var(--bg-muted)] data-highlighted:text-[var(--text-primary)]
												{activeTab === tab.value
													? 'text-[var(--text-primary)] font-medium'
													: 'text-[var(--text-secondary)]'}
											"
											>
												<tab.icon size={16} strokeWidth={2} />
												<span class="flex-1">{tab.label}</span>
												{#if tab.badge}
													<span
														class="text-xs font-mono text-[var(--text-muted)]"
														>{tab.badge}</span
													>
												{/if}
											</DropdownMenu.Item>
										{/each}
									</DropdownMenu.Content>
								</DropdownMenu.Portal>
							</DropdownMenu.Root>
						{/if}
					</div>
				</div>

				<!-- Overview Tab -->
				<Tabs.Content value="overview" aria-label={tabLabel('overview')}>
					<ConversationOverview
						{entity}
						{toolsArray}
						{totalToolCalls}
						projectEncoded={encodedName}
						{continuationSession}
						{continuationLoading}
						{continuationError}
						tasksDone={tasksArray.filter((t) => t.status === 'completed').length}
						tasksTotal={tasksArray.length}
						onNavigate={(tab, at) => {
							openTab(tab);
							if (at) {
								focusAt = at;
							}
						}}
					/>
				</Tabs.Content>

				<!-- Timeline Tab -->
				<Tabs.Content
					value="timeline"
					aria-label={tabLabel('timeline')}
					class="animate-fade-in"
				>
					<h2 class="sr-only">Conversation</h2>
					{#if !tabLoaded.timeline}
						{@render tabSkeleton('Loading timeline')}
					{:else if timelineEvents.length > 0}
						<ConversationTurns
							events={timelineEvents}
							running={turnRunning}
							{waitingFor}
							terminalSessionId={liveStatus?.can_focus_terminal
								? liveStatus.session_id
								: null}
							bind:place
							{shownNotices}
							{currentAgentId}
							{projectPath}
							projectEncoded={encodedName}
							{sessionSlug}
							{focusAt}
							onFocused={() => (focusAt = null)}
						/>
					{:else}
						<EmptyState
							icon={Clock}
							title="No timeline events available"
							description="Timeline events will appear here as they occur"
						/>
					{/if}
				</Tabs.Content>

				<!-- Event Log Tab -->
				<Tabs.Content value="log" aria-label={tabLabel('log')} class="animate-fade-in">
					<h2 class="sr-only">Event log</h2>
					<!-- Built on first opening, then kept, with its search and filters -->
					{#if logOpened}
						<!-- Still tailing when the session ends: the button is the way to the whole log -->
						{#if (isCurrentlyLive || isTailing) && timelineEvents.length > 0}
							<div
								class="mb-4 flex min-h-8 flex-wrap items-center justify-end gap-x-4 gap-y-2"
							>
								{#if isTailing && timelineEventCount > TAIL_COUNT}
									<p class="text-sm text-[var(--text-muted)]">
										Last {TAIL_COUNT} of {timelineEventCount} events
									</p>
								{/if}
								{#if turnRunning && !waitingFor}<WorkingLine />{/if}
								<button
									onclick={toggleTailing}
									class="
										inline-flex items-center gap-1.5 px-3 py-1.5
										text-xs font-medium rounded-[var(--radius-md)] border
										transition-all duration-150 shrink-0
										{isTailing
										? 'bg-[var(--success-subtle)] border-[var(--success)]/50 text-[var(--success)]'
										: 'bg-[var(--bg-base)] border-[var(--border)] text-[var(--text-muted)] hover:border-[var(--success)]/30 hover:bg-[var(--success-subtle)]/50'}
									"
									title={isTailing
										? 'Showing last 3 events - click to show all'
										: 'Click to show only last 3 events'}
									aria-pressed={isTailing}
								>
									<ArrowDown
										size={14}
										strokeWidth={2}
										class={isTailing ? 'animate-pulse' : ''}
									/>
									<span>Tail Events</span>
								</button>
							</div>
						{/if}
						{#if !tabLoaded.timeline}
							{@render tabSkeleton('Loading events')}
						{:else if timelineEvents.length > 0}
							<TimelineRail
								events={logEvents}
								active={activeTab === 'log'}
								isLive={isCurrentlyLive}
								running={turnRunning && !waitingFor}
								{isTailing}
								onToggleTailing={toggleTailing}
								{currentAgentId}
								{projectPath}
								projectEncoded={encodedName}
								{sessionSlug}
								searchQuery={showConversationSearch ? conversationSearchQuery : ''}
								onSearchMatchCount={(count) => {
									searchMatchCount = count;
								}}
								onCurrentMatchChange={(idx) => {
									currentSearchMatch = idx;
								}}
								onEventCountChange={(count) => {
									timelineShownCount = count;
								}}
							/>
						{:else}
							<EmptyState
								icon={Clock}
								title="No timeline events available"
								description="Timeline events will appear here as they occur"
							/>
						{/if}
					{/if}
				</Tabs.Content>

				<!-- Tasks Tab -->
				<Tabs.Content value="tasks" aria-label={tabLabel('tasks')} class="animate-fade-in">
					<TasksTab tasks={tasksArray} />
				</Tabs.Content>

				<!-- Plan Tab -->
				{#if plan}
					<Tabs.Content
						value="plan"
						aria-label={tabLabel('plan')}
						class="animate-fade-in"
					>
						<PlanViewer {plan} embedded={true} />
					</Tabs.Content>
				{/if}

				<!-- Files Tab -->
				<Tabs.Content value="files" aria-label={tabLabel('files')} class="animate-fade-in">
					<div class="space-y-4">
						<div>
							<h2 class="text-lg font-semibold text-[var(--text-primary)]">
								File Activity
							</h2>
							<p class="text-sm text-[var(--text-muted)]">
								All file operations performed during this {entityLabel}
							</p>
						</div>

						{#if !tabLoaded['file-activity']}
							{@render tabSkeleton('Loading file activity')}
						{:else if fileActivities.length > 0}
							<FileActivityTable
								activities={fileActivities}
								{projectPath}
								{currentAgentId}
								{subagentTypes}
								{subagentIdentities}
							/>
						{:else}
							<EmptyState
								icon={FileText}
								title="No file activity recorded"
								description="File operations will appear here when files are accessed"
							/>
						{/if}
					</div>
				</Tabs.Content>

				<!-- Subagents Tab (sessions only) -->
				{#if isMainSession(entity)}
					<Tabs.Content
						value="agents"
						aria-label={tabLabel('agents')}
						class="animate-fade-in"
					>
						<div class="space-y-4">
							<div>
								<h2 class="text-lg font-semibold text-[var(--text-primary)]">
									Subagents ({tabLoaded.subagents
										? subagentsArray.length
										: entity.subagent_count || 0})
								</h2>
								<p class="text-sm text-[var(--text-muted)]">
									What each agent was asked, how it ended, its time and cost, and
									what it handed back
								</p>
							</div>

							{#if !tabLoaded.subagents}
								{@render tabSkeleton('Loading subagents')}
							{:else if isMainEntity && subagentsArray.length > 0}
								<SubagentTable
									agents={subagentsArray}
									projectEncoded={encodedName}
									sessionSlug={entity?.uuid?.slice(0, 8) || sessionSlug}
									liveSubagents={liveStatus?.subagents ?? {}}
								/>
							{:else}
								<div
									class="flex flex-col items-center justify-center rounded-lg border border-dashed border-[var(--border)] py-12"
								>
									<Users
										size={32}
										strokeWidth={1.5}
										class="text-[var(--text-muted)]/50"
									/>
									<p class="mt-2 text-sm text-[var(--text-muted)]">
										No subagents were spawned during this session
									</p>
								</div>
							{/if}
						</div>
					</Tabs.Content>

					<!-- Skills Tab (sessions only, when skills exist) -->
					{#if skillsArray.length > 0}
						<Tabs.Content
							value="skills"
							aria-label={tabLabel('skills')}
							class="animate-fade-in"
						>
							<SkillsPanel skills={skillsArray} projectEncodedName={encodedName} />
						</Tabs.Content>
					{/if}

					<!-- Commands Tab (sessions only, when commands exist) -->
					{#if commandsArray.length > 0}
						<Tabs.Content
							value="commands"
							aria-label={tabLabel('commands')}
							class="animate-fade-in"
						>
							<CommandsPanel
								commands={commandsArray}
								projectEncodedName={encodedName}
							/>
						</Tabs.Content>
					{/if}

					<!-- Tickets Tab (parity with project page tab; same component
						 that previously sat above ConversationView). -->
					<Tabs.Content
						value="tickets"
						aria-label={tabLabel('tickets')}
						class="animate-fade-in"
					>
						{#if sessionUuid}
							<SessionTicketsSection {sessionUuid} {sessionSlug} initial={tickets} />
						{:else}
							<p class="text-sm text-[var(--text-muted)] m-0 px-1 py-6 text-center">
								Session UUID unavailable.
							</p>
						{/if}
					</Tabs.Content>

					<Tabs.Content
						value="shells"
						aria-label={tabLabel('shells')}
						class="animate-fade-in"
					>
						{#if sessionUuid}
							<SessionShellsSection {sessionUuid} active={activeTab === 'shells'} />
						{:else}
							<p class="text-sm text-[var(--text-muted)] m-0 px-1 py-6 text-center">
								Session UUID unavailable.
							</p>
						{/if}
					</Tabs.Content>

					<Tabs.Content
						value="cron"
						aria-label={tabLabel('cron')}
						class="animate-fade-in"
					>
						{#if sessionUuid}
							<SessionCronSection
								{sessionUuid}
								projectEncodedName={encodedName}
								active={activeTab === 'cron'}
							/>
						{:else}
							<p class="text-sm text-[var(--text-muted)] m-0 px-1 py-6 text-center">
								Session UUID unavailable.
							</p>
						{/if}
					</Tabs.Content>
				{/if}

				<!-- Analytics Tab -->
				<Tabs.Content
					value="analytics"
					aria-label={tabLabel('analytics')}
					class="animate-fade-in"
				>
					<div class="space-y-6">
						<div class="flex flex-wrap items-start justify-between gap-3">
							<div>
								<h2 class="text-lg font-semibold text-[var(--text-primary)]">
									{isSubagentSession(entity) ? 'Agent' : 'Session'} Analytics
								</h2>
								<p class="text-sm text-[var(--text-muted)]">
									{showTotal
										? `Usage for this ${entityLabel} plus ${subagentCount === 1 ? 'its 1 subagent' : `all ${subagentCount} subagents`}`
										: `Detailed usage metrics for this ${entityLabel}`}
								</p>
							</div>
							{#if canShowTotal}
								<SegmentedControl
									options={scopeOptions}
									value={analyticsScope}
									size="sm"
									aria-label="Analytics scope"
									onchange={(v) => {
										if (v === 'own' || v === 'total') analyticsScope = v;
									}}
								/>
							{/if}
						</div>

						<SummaryStrip cells={analyticsCells} />

						{#if analyticsTools.length > 0}
							<div class="grid grid-cols-1 gap-6 lg:grid-cols-2">
								<ToolUsageTable
									tools={analyticsTools}
									totalCalls={analyticsToolCalls}
								/>
								<ToolsChart toolsUsed={analyticsToolsRecord} />
							</div>
						{:else}
							<EmptyState
								icon={BarChart3}
								title="No tools used during this {entityLabel}"
								description="Tool usage statistics will appear here when tools are used"
							/>
						{/if}
					</div>
				</Tabs.Content>
			</Tabs.Root>
		{/if}
	{:else}
		<SessionDetailSkeleton />
	{/if}
</div>

<!-- Session Ended Toast Notification -->
{#if sessionEnded}
	<div
		class="
			fixed bottom-4 right-4 z-50
			flex items-center gap-2.5
			px-4 py-3
			bg-[var(--bg-subtle)]
			border border-[var(--border)]
			rounded-lg shadow-lg
			animate-fade-in
		"
	>
		<div class="w-2.5 h-2.5 rounded-full bg-[var(--text-muted)]"></div>
		<span class="text-sm font-medium text-[var(--text-primary)]">
			{entity && isSubagentSession(entity) ? 'Agent' : 'Session'} Ended
		</span>
		<button
			onclick={() => (sessionEnded = false)}
			class="ml-2 p-0.5 text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors rounded"
			aria-label="Dismiss"
		>
			<X size={14} strokeWidth={2} />
		</button>
	</div>
{/if}
