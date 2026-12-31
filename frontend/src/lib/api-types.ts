/**
 * API Type Definitions for Claude Code Karma
 * These interfaces match the FastAPI backend response schemas
 */

// ============================================
// Timeline Events
// ============================================

export type TimelineEventType =
	| 'prompt'
	| 'tool_call'
	| 'subagent_spawn'
	| 'thinking'
	| 'response'
	| 'todo_update'
	| 'command_invocation'
	| 'skill_invocation'
	| 'builtin_command'
	| 'api_error'
	| 'message'
	| 'task_notification'
	| 'scheduled_fire'
	| 'compaction'
	| 'shell_command'
	| 'system_notice'
	| 'system_context';

export type TimelineActorType = 'user' | 'session' | 'subagent' | 'peer_session' | 'system';

export type EndedBy = 'limit' | 'refusal' | 'api_error';

export type EventImportance = 'high' | 'medium' | 'low';

export interface TimelineEvent {
	id: string;
	timestamp: string;
	event_type: TimelineEventType;
	title: string;
	summary?: string;
	actor: string;
	actor_type: TimelineActorType;
	/** Display name for a subagent or peer session */
	actor_name?: string | null;
	/** Claude Code colour name from the agent's meta.json */
	actor_color?: string | null;
	/** Subagent type of the actor, used as the colour fallback */
	actor_agent_type?: string | null;
	metadata: TimelineEventMetadata;
}

export interface TimelineEventMetadata {
	tool_name?: string;
	tool_id?: string;
	has_result?: boolean;
	result_status?: 'success' | 'error';
	result_content?: string;
	spawned_agent_id?: string;
	spawned_agent_slug?: string;
	subagent_type?: string;
	full_content?: string;
	full_thinking?: string;
	full_text?: string;
	/** A reply of more than 100 words */
	is_big_response?: boolean;
	/** Claude stopped after this reply, rather than going on to a tool call */
	ends_turn?: boolean;
	todos?: TodoItem[];
	action?: string;
	count?: number;
	agent_id?: string;
	agent_slug?: string;
	parsed_output?: Record<string, string>;
	command_name?: string;
	is_plugin?: boolean;
	plugin?: string;
	image_attachments?: ImageAttachment[];
	// api_error events
	kind?: EndedBy | string;
	code?: string | null;
	status?: number | null;
	resets_at?: string | null;
	healed?: boolean;
	// system_notice / system_context: kind is a plain string there
	level?: string | null;
	url?: string | null;
	original_model?: string | null;
	fallback_model?: string | null;
	// prompt
	prompt_source?: string | null;
	queued?: boolean;
	is_task_prompt?: boolean;
	// message
	direction?: 'in' | 'out';
	peer_kind?: 'session' | 'agent';
	peer_name?: string | null;
	peer_address?: string | null;
	peer_agent_id?: string | null;
	peer_color?: string | null;
	peer_agent_type?: string | null;
	message_summary?: string | null;
	relayed?: boolean;
	/** The other session of a cross-session message, when the backend could resolve it */
	peer_session_uuid?: string | null;
	peer_project_encoded_name?: string | null;
	// task_notification
	task_id?: string | null;
	task_status?: string | null;
	task_summary?: string | null;
	tool_use_id?: string | null;
	task_kind?: 'agent' | 'shell' | 'monitor' | 'workflow' | 'mcp' | null;
	agent_name?: string | null;
	agent_color?: string | null;
	agent_type?: string | null;
	output_file?: string | null;
	// scheduled_fire
	cron?: string | null;
	wakeup_source?: string | null;
	// compaction
	trigger?: string | null;
	pre_tokens?: number | null;
	// shell_command
	command?: string;
	stderr?: string | null;
	// skill and command invocations
	skill_body?: string | null;
	// subagent_spawn
	spawned_agent_name?: string | null;
	spawned_agent_color?: string | null;
	team_name?: string | null;
	agent_model?: string | null;
	run_in_background?: boolean;
	[key: string]: unknown;
}

// ============================================
// Image Attachments
// ============================================

export interface ImageAttachment {
	media_type: string;
	data: string;
}

// ============================================
// Todo Items
// ============================================

export type TodoStatus = 'pending' | 'in_progress' | 'completed' | 'cancelled';

export interface TodoItem {
	id: string;
	content: string;
	status: TodoStatus;
	activeForm?: string;
}

// ============================================
// File Activity
// ============================================

export type FileOperation = 'read' | 'write' | 'edit' | 'delete' | 'search';

export interface FileActivity {
	timestamp: string;
	path: string;
	operation: FileOperation;
	actor: string;
	actor_type: 'session' | 'subagent';
	tool_name: string;
}

// ============================================
// Tool Usage
// ============================================

export interface ToolUsage {
	tool_name: string;
	count: number;
	by_session?: number;
	by_actor?: Record<string, number>;
}

// ============================================
// Skill Usage
// ============================================

export type SkillCategory = 'bundled_skill' | 'plugin_skill' | 'custom_skill';

export interface SkillUsage {
	name: string;
	count: number;
	is_plugin: boolean;
	plugin: string | null;
	last_used: string | null;
	session_count: number;
	category?: SkillCategory;
	description?: string | null;
}

export type CommandCategory =
	| 'builtin_command'
	| 'bundled_skill'
	| 'plugin_skill'
	| 'plugin_command'
	| 'custom_skill'
	| 'user_command';

export interface CommandUsage {
	name: string;
	count: number;
	source?: 'builtin' | 'plugin' | 'project' | 'user' | 'unknown';
	plugin?: string | null;
	is_plugin?: boolean;
	category?: CommandCategory;
	description?: string | null;
	last_used?: string | null;
	session_count?: number;
	invocation_source?: string;
}

export interface CommandDetailResponse {
	name: string;
	description: string | null;
	category: CommandCategory;
	content: string | null;
	is_plugin: boolean;
	plugin: string | null;
	file_path: string | null;
	calls: number;
	main_calls: number;
	subagent_calls: number;
	manual_calls: number;
	auto_calls: number;
	session_count: number;
	first_used: string | null;
	last_used: string | null;
	trend: Array<{ date: string; calls: number; sessions: number }>;
	sessions: SessionSummary[];
	sessions_total: number;
}

// ============================================
// Analytics
// ============================================

export interface ProjectAnalytics {
	total_sessions: number;
	total_tokens: number;
	total_input_tokens: number;
	total_output_tokens: number;
	total_duration_seconds: number;
	estimated_cost_usd: number;
	models_used: Record<string, number>;
	cache_hit_rate: number;
	tools_used: Record<string, number>;
	sessions_by_date: Record<string, number>;
	tokens_by_date: Record<string, number>;
	cost_by_date: Record<string, number>;
	projects_active: number;
	temporal_heatmap: number[][];
	peak_hours: number[];
	models_categorized: Record<string, number>;
	models_categorized_tokens: Record<string, number>;
	models_categorized_cost: Record<string, number>;
	time_distribution: TimeDistribution;
	work_mode_distribution: WorkModeDistribution;
}

export type AnalyticsMetric = 'sessions' | 'tokens' | 'cost';

export interface TimeDistribution {
	morning_pct: number;
	afternoon_pct: number;
	evening_pct: number;
	night_pct: number;
	dominant_period: string;
}

export interface WorkModeDistribution {
	exploration_pct: number;
	building_pct: number;
	testing_pct: number;
	primary_mode: string;
}

export interface SessionAnalytics {
	total_cost: number;
	total_input_tokens: number;
	total_output_tokens: number;
	duration_seconds: number;
	cache_hit_rate: number;
	tools_used: Record<string, number>;
}

// ============================================
// Session
// ============================================

/**
 * Lightweight chain info embedded in session summaries.
 * Provides just enough info to show chain badges and handle URL disambiguation.
 */
export interface SessionChainInfoSummary {
	chain_id: string; // Chain identifier (slug)
	position: number; // Position in chain (0=first)
	total: number; // Total sessions in chain
	is_root: boolean; // First in chain
	is_latest: boolean; // Most recent in chain
}

export interface SessionSummary {
	ended_by?: EndedBy | null;
	ended_resets_at?: string | null;
	limit_hit_count?: number;
	uuid: string;
	slug: string;
	message_count: number;
	start_time: string;
	end_time?: string;
	duration_seconds?: number;
	models_used: string[];
	subagent_count: number;
	has_todos: boolean;
	todo_count?: number;
	initial_prompt?: string;
	git_branches: string[];
	status?: 'active' | 'completed' | 'error';
	error_message?: string;
	total_input_tokens?: number;
	total_output_tokens?: number;
	total_cost?: number;
	cache_hit_rate?: number;
	cache_read_tokens?: number;
	tools_used?: Record<string, number>;
	working_directories?: string[];
	project_path?: string;
	project_encoded_name?: string;
	project_slug?: string;
	project_display_name?: string;
	// Chain info - present when session is part of a resumed chain (multiple sessions with same slug)
	chain_info?: SessionChainInfoSummary;
	// Session titles - human-readable names generated by Claude (SessionTitleMessage)
	session_titles?: string[];
	chain_title?: string;
	/** Name the user gave with /rename or --name; display only, never in a URL */
	session_name?: string | null;
	/** Session origin: 'desktop' for Claude Desktop sessions, undefined for CLI */
	session_source?: 'desktop' | null;
	/** Name of the other computer this session was synced from; null = this machine */
	machine?: string | null;
	/** Input + output + cache reads/writes incl. subagents (SQLite-backed lists only) */
	tokens_with_subagents?: number | null;
	/** Cost incl. subagents in USD (SQLite-backed lists only) */
	cost_with_subagents?: number | null;
}

/**
 * Structured compaction summary with trigger and token metadata.
 * Represents actual context compaction events (CompactBoundaryMessage).
 */
export interface CompactionSummary {
	summary: string;
	trigger?: 'auto' | 'manual';
	pre_tokens?: number;
	timestamp?: string;
}

export interface SessionDetail extends SessionSummary {
	/** When the turn that ended it came, and the first line of what it said (with ended_by) */
	ended_at?: string | null;
	ended_message?: string | null;
	timeline?: TimelineEvent[];
	files_accessed?: FileActivitySummary[];
	file_activity?: FileActivity[];
	subagents?: SubagentSummary[];
	messages?: Message[];
	todos?: TodoItem[];
	// Tasks (new task system with dependencies - v2.1.16+)
	tasks?: Task[];
	// Chain detection (lightweight flag)
	has_chain?: boolean;
	// Continuation session detection
	is_continuation_marker?: boolean;
	file_snapshot_count?: number;
	// Project context (summaries from PREVIOUS sessions loaded at session start)
	project_context_summaries?: string[];
	project_context_leaf_uuids?: string[];
	// Session titles (SessionTitleMessage - NOT compaction, just naming)
	session_titles?: string[];
	// Session compaction (TRUE compaction from CompactBoundaryMessage)
	was_compacted?: boolean;
	compaction_summary_count?: number;
	compaction_summaries?: CompactionSummary[];
	message_type_breakdown?: Record<string, number>;
	// Skill usage tracking
	skills_used?: SkillUsage[];
	// Command usage tracking (user-authored slash commands)
	commands_used?: CommandUsage[];
	// Image attachments from the initial prompt
	initial_prompt_images?: ImageAttachment[];
	// Usage summed across all subagents at every spawn depth
	subagent_input_tokens?: number;
	subagent_output_tokens?: number;
	subagent_cache_read_tokens?: number;
	subagent_cost?: number;
}

/**
 * Information about a session found by message UUID lookup.
 * Used to link continuation marker sessions to their continuation sessions.
 */
export interface ContinuationSessionInfo {
	session_uuid: string;
	project_encoded_name: string;
	slug: string | null;
}

export interface FileActivitySummary {
	path: string;
	operations: FileOperation[];
	read_count: number;
	write_count: number;
	edit_count: number;
}

/**
 * SubagentSummary matches the API response from /sessions/{uuid}/subagents
 */
export interface SubagentSummary {
	ended_by?: EndedBy | null;
	ended_resets_at?: string | null;
	limit_hit_count?: number;
	agent_id: string;
	slug: string | null;
	subagent_type: string | null;
	tools_used: Record<string, number>;
	message_count: number;
	initial_prompt: string | null;
	/** Name the agent was given when spawned (null for unnamed agents and old sessions) */
	name?: string | null;
	/** Claude Code colour name; the same value as the timeline's actor_color */
	color?: string | null;
	team_name?: string | null;
	/** What it was asked to use, often an alias or null; models_used is what ran */
	model?: string | null;
	/** Models its replies came from, most used first */
	models_used?: string[];
	/** Short task description from the spawn call */
	description?: string | null;
	/** The agent's last text reply: what it handed back (up to 2,000 characters) */
	result?: string | null;
	/** Estimated cost in USD */
	total_cost?: number;
	input_tokens?: number;
	output_tokens?: number;
	start_time?: string | null;
	end_time?: string | null;
	/** Active time, idle gaps capped like a session's */
	duration_seconds?: number | null;
}

/**
 * @deprecated Use SubagentSummary instead - this was the old transformed format
 */
export interface SubagentInfo {
	id: string;
	type: string;
	description?: string;
	start_time: string;
	end_time: string;
	duration_seconds: number;
}

export interface Message {
	role: 'user' | 'assistant';
	content: string;
	timestamp: string;
}

// ============================================
// Project
// ============================================

export interface Project {
	path: string;
	encoded_name: string;
	slug: string;
	display_name: string;
	session_count: number;
	agent_count: number;
	exists: boolean;
	is_git_repository: boolean;
	git_root_path?: string;
	is_nested_project: boolean;
	/** Start time of the most recent session (from project list API) */
	latest_session_time?: string;
	/** Input + output + cache reads/writes incl. subagents (project list API, SQLite only) */
	total_tokens?: number | null;
	/** Cost incl. subagents in USD (project list API, SQLite only) */
	total_cost?: number | null;
	/** Sessions array (only populated in project detail API) */
	sessions?: SessionSummary[];
}

export interface BranchSummary {
	name: string;
	session_count: number;
	last_active?: string;
	is_active: boolean;
}

export interface BranchesData {
	branches: BranchSummary[];
	active_branches: string[];
	sessions_by_branch: Record<string, string[]>;
}

// ============================================
// UI Navigation Types
// ============================================

export interface Breadcrumb {
	label: string;
	href?: string;
}

// ============================================
// Filter Types
// ============================================

export type FilterCategory =
	| 'prompt'
	| 'command'
	| 'thinking'
	| 'response'
	| 'big_response'
	| 'ask_user'
	| 'tool_call'
	| 'mcp_tool'
	| 'skill'
	| 'task'
	| 'error'
	| 'subagent'
	| 'message'
	| 'background'
	| 'api_error'
	| 'notice'
	| 'system';

export type FilterCounts = Record<FilterCategory, number>;

export interface TimeRangeFilter {
	type: 'preset' | 'custom';
	value: string;
	startDate?: Date;
	endDate?: Date;
}

// Analytics time filter types
export type AnalyticsFilterPeriod =
	| 'all'
	| '6h'
	| '12h'
	| '24h'
	| '48h'
	| 'this_week'
	| 'last_week'
	| '2_weeks_ago'
	| 'this_month'
	| 'last_month';

export interface AnalyticsFilterOption {
	id: AnalyticsFilterPeriod;
	label: string;
	group: 'Hours' | 'Weeks' | 'Months' | null;
}

// ============================================
// Stats Display
// ============================================

export interface StatItem {
	title: string;
	value: string | number;
	description?: string;
	footnote?: string;
	tokenIn?: number;
	tokenOut?: number;
}

// ============================================
// Claude Code Settings (~/.claude/settings.json)
// ============================================

export type PermissionMode =
	| 'default'
	| 'manual' // alias for 'default'
	| 'acceptEdits'
	| 'plan'
	| 'auto'
	| 'delegate' // undocumented, so not offered
	| 'dontAsk'
	| 'bypassPermissions';

export interface PermissionsConfig {
	allow?: string[];
	deny?: string[];
	defaultMode?: PermissionMode;
}

export interface StatusLineConfig {
	type: 'command' | 'disabled';
	command?: string;
	padding?: number;
}

export type NotifChannel =
	| 'auto'
	| 'iterm2'
	| 'terminal_bell'
	| 'iterm2_with_bell'
	| 'kitty'
	| 'ghostty'
	| 'notifications_disabled';

export type EditorMode = 'normal' | 'vim';

export type AutoUpdatesChannel = 'latest' | 'stable';

export interface SpellcheckConfig {
	enabled?: boolean;
	checker?: 'aspell' | 'hunspell' | 'ispell' | 'auto';
	language?: string;
	color?: string;
}

export interface ClaudeSettings {
	permissions?: PermissionsConfig;
	statusLine?: StatusLineConfig;
	enabledPlugins?: Record<string, boolean>;
	alwaysThinkingEnabled?: boolean;
	cleanupPeriodDays?: number;
	env?: Record<string, string>;
	model?: string;
	hooks?: Record<string, unknown>;
	spellcheck?: SpellcheckConfig;
	preferredNotifChannel?: NotifChannel;
	editorMode?: EditorMode;
	includeCoAuthoredBy?: boolean;
	attribution?: false | { commit?: string; pr?: string; sessionUrl?: boolean };
	autoUpdatesChannel?: AutoUpdatesChannel;
	verbose?: boolean;
}

export interface SettingsEnvironment {
	spellcheckers: string[];
	settingsPath: string;
}

// Permission mode options with labels and descriptions for the settings UI
export const PERMISSION_MODE_OPTIONS: {
	label: string;
	value: PermissionMode;
	description: string;
}[] = [
	{
		label: 'Auto',
		value: 'auto',
		description:
			'Runs without routine prompts. A background check reviews shell commands and network requests first'
	},
	{
		label: 'Manual',
		value: 'default',
		description: 'Asks before most actions other than reading files in your project'
	},
	{
		label: 'Auto-accept Edits',
		value: 'acceptEdits',
		description: 'Approves file edits and common file commands; other actions still prompt'
	},
	{
		label: 'Plan Mode',
		value: 'plan',
		description: 'Claude reads and plans before it changes anything'
	},
	{
		label: 'Pre-approved Only',
		value: 'dontAsk',
		description: 'Denies anything that would prompt, unless it is allowed in the list below'
	},
	{
		label: 'Bypass All',
		value: 'bypassPermissions',
		description: 'Skips all permission checks. Only use in isolated environments'
	}
];

// Retention period options for the settings UI
export const RETENTION_OPTIONS = [
	{ label: '30 days', value: 30 },
	{ label: '60 days', value: 60 },
	{ label: '90 days', value: 90 },
	{ label: 'Forever', value: 99999 }
] as const;

export type RetentionValue = (typeof RETENTION_OPTIONS)[number]['value'];

// ============================================
// Archived/History Types
// ============================================

export interface ArchivedPrompt {
	timestamp: string;
	display: string;
	session_id?: string;
}

export interface DateRange {
	start: string;
	end: string;
}

export interface ArchivedSession {
	session_id: string;
	first_prompt_preview: string;
	prompt_count: number;
	date_range: DateRange;
	is_orphan: boolean;
	prompts: ArchivedPrompt[];
}

export interface ArchivedProject {
	project_path: string;
	project_name: string;
	display_name?: string;
	encoded_name: string;
	session_count: number;
	prompt_count: number;
	date_range: DateRange;
	sessions: ArchivedSession[];
}

export interface ArchivedPromptsResponse {
	projects: ArchivedProject[];
	total_archived_sessions: number;
	total_archived_prompts: number;
}

export interface ProjectArchivedResponse {
	project_name: string;
	project_path: string;
	sessions: ArchivedSession[];
	total_sessions: number;
	total_prompts: number;
}

// ============================================
// Live Sessions
// ============================================

export type LiveSessionState =
	| 'STARTING'
	| 'LIVE'
	| 'WAITING'
	| 'STOPPED'
	| 'STALE'
	| 'INTERRUPTED'
	| 'ENDED';
export type LiveSessionStatus =
	| 'starting'
	| 'active'
	| 'idle'
	| 'waiting'
	| 'stopped'
	| 'ended'
	| 'stale'
	| 'interrupted';

/** error: ended by an API error/limit; interrupted: still running when its session ended. */
export type SubagentStatus = 'running' | 'completed' | 'error' | 'interrupted';

/** Why a turn ended on an API error or usage limit (StopFailure hook). */
export interface StopError {
	kind: 'limit' | 'api_error';
	code: string;
	details: string | null;
	message: string | null;
	at: string | null;
}

export interface SubagentState {
	agent_id: string;
	agent_type: string;
	status: SubagentStatus;
	transcript_path: string | null;
	started_at: string | null;
	completed_at: string | null;
	duration_ms: number | null;
	stop_error?: StopError | null;
}

export interface LiveSessionSummary {
	session_id: string;
	state: LiveSessionState;
	status: LiveSessionStatus;
	cwd: string;
	project_encoded_name: string | null;
	project_slug?: string;
	started_at: string;
	updated_at: string;
	duration_seconds: number;
	idle_seconds: number;
	last_hook: string;
	permission_mode: string;
	end_reason: string | null;
	stop_error?: StopError | null;
	// Session stats (from JSONL for live updates)
	message_count: number | null;
	subagent_count: number | null;
	slug: string | null;
	session_name?: string | null;
	// Transcript validation
	transcript_exists: boolean;
	// Subagent tracking
	subagents: Record<string, SubagentState>;
	active_subagent_count: number;
	total_subagent_count: number;
	// Terminal focus ("open terminal" button)
	terminal?: TerminalInfo | null;
	can_focus_terminal?: boolean;
	// Remote Control toggle (session-page only; null on list endpoints)
	remote_control?: RemoteControlState | null;
	can_remote_control?: boolean;
	/** What the session waits on the user for, from the call the hook stored, else its transcript; null or absent when nothing */
	waiting_for?: 'question' | 'plan' | 'permission' | null;
}

/** Current Remote Control state for a session, read from its transcript. */
export interface RemoteControlState {
	/** on = RC active, off = not active, unknown = could not parse the transcript. */
	state: 'on' | 'off' | 'unknown';
	/** claude.ai/code URL to reach the session (when RC is on). */
	url: string | null;
	/** Timestamp of the bridge_status line this reflects. */
	at: string | null;
}

/** Result of typing /remote-control into a session's terminal. */
export interface RemoteControlToggleResult {
	sent: boolean;
	method: string;
	detail: string;
	confirmed: boolean;
	state: 'on' | 'off' | 'unknown';
	url: string | null;
}

/** Terminal/pane identity captured for a live session (for window focus). */
export interface TerminalInfo {
	tmux: boolean;
	tmux_pane: string | null;
	term_program: string | null;
	term_session_id: string | null;
	window_id: string | null;
	pid: number | null;
	/** Controlling tty captured while the process was alive, e.g. '/dev/ttys006'. */
	tty: string | null;
	/** iTerm2 session id (ITERM_SESSION_ID), e.g. 'w0t2p0:UUID'. */
	iterm_session_id: string | null;
	/** macOS bundle id of the spawning app (__CFBundleIdentifier). */
	bundle_id: string | null;
}

/** Result of attempting to focus a session's terminal window/pane. */
export interface TerminalFocusResult {
	focused: boolean;
	method: string;
	detail: string;
}

// ============================================
// Agent Session View (Subagent Detail)
// ============================================

/**
 * Navigation context for both sessions and subagents.
 * Enables unified breadcrumb navigation and back links.
 */
export interface ConversationContext {
	project_encoded_name: string;
	parent_session_uuid?: string | null;
	parent_session_slug?: string | null;
}

/**
 * Detailed information about a subagent's conversation.
 * Mirrors SessionDetail but for subagent JSONL files.
 */
export interface SubagentSessionDetail {
	ended_by?: EndedBy | null;
	ended_resets_at?: string | null;
	/** When the turn that ended it came, and the first line of what it said (with ended_by) */
	ended_at?: string | null;
	ended_message?: string | null;
	limit_hit_count?: number;
	agent_id: string;
	slug: string | null;
	is_subagent: true;
	context: ConversationContext;

	// Conversation metrics
	message_count: number;
	/** Models its replies came from, most used first */
	models_used?: string[];
	start_time: string | null;
	end_time: string | null;
	duration_seconds: number | null;

	// Token analytics
	total_input_tokens: number;
	total_output_tokens: number;
	cache_hit_rate: number;
	cache_read_tokens?: number;
	total_cost: number;

	// Tool usage
	tools_used: Record<string, number>;

	// Context
	git_branches: string[];
	working_directories: string[];

	// Subagent-specific metadata
	subagent_type: string | null;
	initial_prompt: string | null;
	name?: string | null;
	color?: string | null;
	team_name?: string | null;
	model?: string | null;
	description?: string | null;
}

/**
 * Union type for conversation entities that can be displayed
 * in the unified ConversationView component.
 */
export type ConversationEntity = SessionDetail | SubagentSessionDetail;

/**
 * Type guard to check if an entity is a subagent session.
 */
export function isSubagentSession(entity: ConversationEntity): entity is SubagentSessionDetail {
	return 'is_subagent' in entity && entity.is_subagent === true;
}

/**
 * Type guard to check if an entity is a main session.
 */
export function isMainSession(entity: ConversationEntity): entity is SessionDetail {
	return !('is_subagent' in entity) || entity.is_subagent !== true;
}

// ============================================================================
// Session Relationship Types
// ============================================================================

/**
 * Types of relationships between sessions.
 */
export type RelationshipType = 'resumed_from' | 'provided_context_to' | 'forked_from';

/**
 * Represents a directed relationship between two sessions.
 * Used for displaying session chains and context inheritance.
 */
export interface SessionRelationship {
	source_uuid: string;
	target_uuid: string;
	relationship_type: RelationshipType;
	source_slug?: string;
	target_slug?: string;
	detected_via: string;
	confidence: number;
	source_end_time?: string;
	target_start_time?: string;
}

/**
 * A node in a session chain, representing one session's position.
 * Used for frontend display of session chains/families.
 */
export interface SessionChainNode {
	uuid: string;
	slug?: string;
	start_time?: string;
	end_time?: string;
	is_current: boolean;
	chain_depth: number;
	parent_uuid?: string;
	children_uuids: string[];
	was_compacted: boolean;
	is_continuation_marker: boolean;
	message_count: number;
	initial_prompt?: string;
}

/**
 * Complete session chain for a given session.
 * Contains the full tree of related sessions from root ancestor to leaf descendants.
 */
export interface SessionChain {
	current_session_uuid: string;
	nodes: SessionChainNode[];
	root_uuid?: string;
	total_sessions: number;
	max_depth: number;
	total_compactions: number;
}

// ============================================================================
// Task Types (Claude Code v2.1.16+)
// ============================================================================

/**
 * Status of a task in the structured work plan.
 */
export type TaskStatus = 'pending' | 'in_progress' | 'completed';

/**
 * A task from Claude Code's structured task system.
 * Tasks represent planned work items with dependencies.
 */
export interface Task {
	id: string; // Numeric string: "1", "2", "3"
	subject: string; // Brief title (imperative form)
	description: string; // Detailed description
	status: TaskStatus;
	active_form: string | null; // Present-tense verb form (e.g., "Running tests")
	blocks: string[]; // Task IDs this task blocks
	blocked_by: string[]; // Task IDs blocking this task
	updated_at?: string; // ISO timestamp of last modification (for incremental fetching)
}

/**
 * Task with computed state for UI rendering.
 */
export interface TaskWithState extends Task {
	isBlocked: boolean; // Has incomplete blockers
	isReady: boolean; // Pending with no blockers
}

// ============================================================================
// Agent Usage Analytics Types
// ============================================================================

/**
 * Agent category for filtering in the UI.
 */
export type AgentCategory =
	| 'all'
	| 'builtin'
	| 'plugin'
	| 'custom'
	| 'project'
	| 'claude_tax'
	| 'unknown';

/**
 * Summary of an agent's usage across all sessions.
 */
export interface AgentUsageSummary {
	subagent_type: string;
	plugin_source: string | null;
	agent_name: string;
	category: string;
	total_runs: number;
	total_cost_usd: number;
	total_input_tokens: number;
	total_output_tokens: number;
	avg_duration_seconds: number;
	projects_used_in: string[];
	first_used: string | null;
	last_used: string | null;
	has_definition: boolean;
}

/**
 * Extended agent usage details including tool breakdown and project usage.
 */
export interface AgentUsageDetail extends AgentUsageSummary {
	top_tools: Record<string, number>;
	top_skills: Record<string, number>;
	top_commands: Record<string, number>;
	usage_by_project: Record<string, number>;
}

/**
 * Detailed information about an agent (including plugin agents).
 * From GET /agents/info/{agent_name}
 */
export interface AgentInfo {
	name: string;
	description: string | null;
	capabilities: string[] | null;
	content: string | null;
	is_plugin: boolean;
	plugin: string | null;
	file_path: string | null;
}

/**
 * Response from /agents/usage endpoint.
 */
export interface AgentUsageListResponse {
	agents: AgentUsageSummary[];
	total: number;
	page: number;
	per_page: number;
	total_pages: number;
	total_runs: number;
	total_cost_usd: number;
	by_category: Record<string, number>;
}

/**
 * Single agent invocation record from history endpoint.
 */
export interface AgentInvocation {
	agent_id: string;
	session_uuid: string;
	session_slug: string | null;
	project_encoded_name: string;
	project_display_name?: string;
	invoked_at: string | null;
	duration_seconds: number | null;
	input_tokens: number;
	output_tokens: number;
	cost_usd: number;
	description: string | null;
}

/**
 * Paginated response for agent invocation history.
 */
export interface AgentInvocationHistoryResponse {
	items: AgentInvocation[];
	total: number;
	page: number;
	per_page: number;
	total_pages: number;
}

// ============================================================================
// Plan Types
// ============================================================================

/**
 * Plan summary from /plans endpoint.
 * Represents basic metadata for a plan without full content.
 */
export interface PlanSummary {
	slug: string;
	title: string | null;
	preview: string;
	word_count: number;
	created: string;
	modified: string;
	size_bytes: number;
}

/**
 * Plan detail from /plans/{slug} or /sessions/{uuid}/plan endpoint.
 * Extends PlanSummary with full markdown content.
 */
export interface PlanDetail extends PlanSummary {
	content: string; // Full markdown content
}

/**
 * Session context for a plan - links plan to its origin session.
 */
export interface PlanSessionContext {
	session_uuid: string;
	session_slug: string;
	project_encoded_name: string;
	project_path: string;
	git_branches: string[];
}

/**
 * Plan with its associated session and project context.
 * Used by /plans/with-context endpoint.
 */
export interface PlanWithContext extends PlanSummary {
	session_context: PlanSessionContext | null;
}

/**
 * Paginated response for /plans/with-context endpoint.
 */
export interface PlanListResponse {
	plans: PlanWithContext[];
	total: number;
	page: number;
	per_page: number;
	total_pages: number;
}

/**
 * A session that interacted with a plan file (read/write/edit).
 * Used by /plans/{slug}/sessions endpoint.
 */
export interface PlanRelatedSession {
	session_uuid: string;
	session_slug: string;
	project_encoded_name: string;
	operation: 'read' | 'write' | 'edit';
	timestamp: string;
}

/**
 * Plan statistics from /plans/stats endpoint.
 */
export interface PlanStats {
	total_plans: number;
	total_words: number;
	total_size_bytes: number;
	oldest_plan: string | null;
	newest_plan: string | null;
}

/**
 * Type classification for a memory file (from YAML frontmatter).
 */
export type MemoryFileType = 'user' | 'feedback' | 'project' | 'reference';

/**
 * Per-file metadata for one entry in the memory directory.
 * Returned in the `files` array of a ProjectMemory response.
 */
export interface MemoryFileMeta {
	filename: string;
	name: string;
	description: string;
	type: MemoryFileType | null;
	word_count: number;
	size_bytes: number;
	modified: string;
	linked_from_index: boolean;
}

/**
 * The MEMORY.md index entry returned alongside files[].
 * Contains the full content (no frontmatter expected) plus stats.
 */
export interface ProjectMemoryIndexEntry {
	content: string;
	word_count: number;
	size_bytes: number;
	modified: string;
	exists: boolean;
}

/**
 * Response from /projects/{encoded_name}/memory endpoint.
 * Wraps the index entry plus metadata for every other *.md file
 * in the project's memory/ directory.
 */
export interface ProjectMemory {
	index: ProjectMemoryIndexEntry;
	files: MemoryFileMeta[];
}

/**
 * Response from /projects/{encoded_name}/memory/files/{filename} endpoint.
 * Returns the full body content of one child memory file (frontmatter stripped).
 */
export interface ProjectMemoryFile {
	filename: string;
	name: string;
	description: string;
	type: MemoryFileType | null;
	content: string;
	word_count: number;
	size_bytes: number;
	modified: string;
}

// ============================================================================
// Sessions List Types (for /sessions/all endpoint)
// ============================================================================

/**
 * Filter option for project dropdown in global sessions view.
 * Provides available projects with session counts for filtering.
 */
export interface ProjectFilterOption {
	encoded_name: string; // Encoded project directory name (e.g., "-Users-repo")
	slug: string; // URL-friendly slug
	display_name: string; // Human-readable display name
	path: string; // Original project path
	name: string; // Human-readable project name
	session_count: number; // Number of sessions in this project
}

/**
 * Session with full project context for global sessions view.
 * Extends SessionSummary with project information for display.
 */
export interface SessionWithContext extends SessionSummary {
	project_path: string; // Original project path (for display)
	project_name: string; // Human-readable project name (last path component)
}

/**
 * Response from GET /sessions/all endpoint.
 * Provides paginated sessions with project filter options.
 */
export interface AllSessionsResponse {
	sessions: SessionWithContext[];
	total: number; // Total matching filtered results
	page: number; // Current page number (1-indexed)
	per_page: number; // Items per page (default 200)
	total_pages: number; // Total number of pages
	projects: ProjectFilterOption[]; // Available projects for filtering
}

// ============================================================================
// Skill Detail Types
// ============================================================================

/**
 * Information about a skill's definition and metadata.
 */
export interface SkillInfo {
	name: string;
	description: string | null;
	content: string | null;
	is_plugin: boolean;
	plugin: string | null;
	file_path: string | null;
}

/**
 * Response from GET /skills/{skill_name}/sessions endpoint.
 */
export interface SkillSessionsResponse {
	skill_name: string;
	sessions: SessionWithContext[];
	total_count: number;
}

// ============================================================================
// Plan Annotation Types
// ============================================================================

/**
 * Type of annotation that can be applied to plan text.
 */
export type AnnotationType =
	| 'DELETION'
	| 'INSERTION'
	| 'REPLACEMENT'
	| 'COMMENT'
	| 'GLOBAL_COMMENT';

/**
 * An annotation on a plan, representing feedback or requested changes.
 */
export interface PlanAnnotation {
	id: string;
	type: AnnotationType;
	original_text: string;
	new_text?: string;
	comment?: string;
	created: string;
	creator?: string;
	line_start?: number;
	line_end?: number;
}

/**
 * Response from GET /plans/{slug}/annotations endpoint.
 */
export interface PlanAnnotationsResponse {
	annotations: PlanAnnotation[];
}

/**
 * Request body for POST /plans/{slug}/annotations endpoint.
 */
export interface CreateAnnotationRequest {
	type: AnnotationType;
	original_text: string;
	new_text?: string;
	comment?: string;
	line_start?: number;
	line_end?: number;
}

// ============================================================================
// Plan Decision Types
// ============================================================================

/**
 * Type of decision made on a plan.
 */
export type DecisionType = 'APPROVED' | 'CHANGES_REQUESTED';

/**
 * A decision made on a plan (approve or request changes).
 */
export interface PlanDecision {
	id: string;
	type: DecisionType;
	feedback?: string;
	created: string;
	creator?: string;
	annotation_ids: string[];
}

/**
 * Current status of a plan's review state.
 */
export interface PlanStatus {
	status: 'pending' | 'approved' | 'changes_requested';
	latest_decision?: PlanDecision;
	total_decisions: number;
	approved_count: number;
	changes_requested_count: number;
}

/**
 * Request body for POST /plans/{slug}/decision endpoint.
 */
export interface CreateDecisionRequest {
	type: DecisionType;
	feedback?: string;
	annotation_ids?: string[];
}

// ============================================================================
// Session Search Types
// ============================================================================

/**
 * Search scope for session search.
 * Matches API SearchScope enum for serialization.
 */
export type SearchScope = 'both' | 'titles' | 'prompts';

/**
 * Multi-select search scope for UI.
 * Both can be true (default), but at least one must be true.
 */
export interface SearchScopeSelection {
	titles: boolean;
	prompts: boolean;
}

/**
 * Convert multi-select scope to API scope string.
 */
export function scopeSelectionToApi(selection: SearchScopeSelection): SearchScope {
	if (selection.titles && selection.prompts) return 'both';
	if (selection.titles) return 'titles';
	return 'prompts';
}

/**
 * Convert API scope string to multi-select scope.
 */
export function apiToScopeSelection(scope: SearchScope): SearchScopeSelection {
	return {
		titles: scope === 'both' || scope === 'titles',
		prompts: scope === 'both' || scope === 'prompts'
	};
}

/**
 * Session status filter for unified filtering.
 * 'live' shows sessions from LiveSessionsSection, 'completed' shows historical.
 */
export type SessionStatusFilter = 'all' | 'live' | 'completed';

/**
 * Live session sub-status for granular filtering.
 * Maps to LiveSessionStatus values including 'starting' and 'ended' (recently ended within 45min).
 */
export type LiveSubStatus =
	| 'starting'
	| 'active'
	| 'idle'
	| 'waiting'
	| 'stopped'
	| 'stale'
	| 'interrupted'
	| 'ended';

/**
 * All live sub-statuses for default state.
 */
export const ALL_LIVE_SUB_STATUSES: LiveSubStatus[] = [
	'starting',
	'active',
	'idle',
	'waiting',
	'stopped',
	'stale',
	'interrupted',
	'ended'
];

/**
 * Counts for each live sub-status.
 */
export interface LiveStatusCounts {
	total: number;
	starting: number;
	active: number;
	idle: number;
	waiting: number;
	stopped: number;
	stale: number;
	interrupted: number;
	ended: number;
}

/**
 * Date range presets for session search.
 */
export type SearchDateRange = 'all' | 'today' | '7d' | '30d' | 'custom';

/**
 * Search filters state for session search UI.
 */
export interface SearchFilters {
	query: string;
	/** Search tokens for multi-term AND search (max 7) */
	tokens: string[];
	scope: SearchScope;
	status: SessionStatusFilter;
	dateRange: SearchDateRange;
	customStart?: Date;
	customEnd?: Date;
	/** Live sub-statuses to show when status is 'live' or 'all' */
	liveSubStatuses?: LiveSubStatus[];
}

/**
 * Status filter option from API response.
 * Provides status counts for filter dropdown.
 */
export interface StatusFilterOption {
	value: string;
	label: string;
	count: number;
}

/**
 * Filter chip for displaying active filters.
 */
export interface FilterChip {
	key: keyof SearchFilters;
	label: string;
	value: string;
}

/**
 * Extended AllSessionsResponse with search enhancements.
 */
export interface AllSessionsResponseWithFilters extends AllSessionsResponse {
	status_options: StatusFilterOption[];
	applied_filters: {
		search?: string;
		scope?: SearchScope;
		status?: SessionStatusFilter;
		start_ts?: number;
		end_ts?: number;
	};
}

// ============================================================================
// Usage Trend Types (shared by skills & agents trend endpoints)
// ============================================================================

/**
 * Single data point in a usage trend.
 */
export interface UsageTrendItem {
	date: string;
	count: number;
}

/**
 * Generic usage trend response for skills and agents.
 * Returned by GET /skills/usage/trend and GET /agents/usage/trend.
 */
export interface UsageTrendResponse {
	total: number;
	by_item: Record<string, number>;
	trend: UsageTrendItem[];
	trend_by_item?: Record<string, UsageTrendItem[]>;
	first_used: string | null;
	last_used: string | null;
}

// ============================================================================
// Plugin Types
// ============================================================================

/**
 * Daily usage data point for trend charts.
 */
export interface DailyUsage {
	date: string;
	agent_runs: number;
	skill_invocations: number;
	command_invocations: number;
	mcp_tool_calls: number;
	cost_usd: number;
}

/**
 * Capabilities provided by a plugin.
 */
export interface PluginCapabilities {
	plugin_name: string;
	agents: string[];
	skills: string[];
	commands: string[];
	mcp_tools: string[];
	hooks: string[];
}

/**
 * Usage analytics for a plugin.
 */
export interface PluginUsageStats {
	plugin_name: string;
	total_agent_runs: number;
	total_skill_invocations: number;
	total_command_invocations: number;
	total_mcp_tool_calls: number;
	estimated_cost_usd: number;
	by_agent: Record<string, number>;
	by_skill: Record<string, number>;
	by_command: Record<string, number>;
	by_mcp_tool: Record<string, number>;
	by_agent_daily: Record<string, Record<string, number>>;
	by_skill_daily: Record<string, Record<string, number>>;
	by_command_daily: Record<string, Record<string, number>>;
	by_mcp_tool_daily: Record<string, Record<string, number>>;
	trend: DailyUsage[];
	first_used: string | null;
	last_used: string | null;
}

/**
 * Plugin summary for listing page.
 */
export interface PluginSummary {
	name: string;
	installation_count: number;
	scopes: string[];
	latest_version: string;
	latest_update: string | null;
	agent_count: number;
	skill_count: number;
	command_count: number;
	total_runs: number;
	estimated_cost_usd: number;
	days_since_update: number;
	description: string | null;
	is_official: boolean;
}

/**
 * Plugin installation details.
 */
export interface PluginInstallation {
	plugin_name: string;
	scope: string;
	install_path: string;
	version: string;
	installed_at: string;
	last_updated: string;
}

/**
 * Plugin detail for detail page.
 */
export interface PluginDetail {
	name: string;
	description: string | null;
	installations: PluginInstallation[];
	capabilities: PluginCapabilities | null;
	usage: PluginUsageStats | null;
}

/**
 * Response from GET /plugins endpoint.
 */
export interface PluginsOverview {
	version: number;
	total_plugins: number;
	total_installations: number;
	plugins: PluginSummary[];
}

/**
 * Detail for a single plugin command with markdown content.
 */
export interface PluginCommandDetail {
	name: string;
	content: string | null;
}

/**
 * Response from GET /plugins/{name}/commands endpoint.
 */
export interface PluginCommandsResponse {
	plugin_name: string;
	commands: PluginCommandDetail[];
}

// ============================================================================
// MCP Tools Types
// ============================================================================

/**
 * Summary of a single MCP tool within a server.
 */
export interface McpToolSummary {
	name: string;
	full_name: string;
	calls: number;
	session_count: number;
	main_calls: number;
	subagent_calls: number;
}

/**
 * Summary of an MCP server and its tools.
 */
export interface McpServer {
	name: string;
	display_name: string;
	source: 'plugin' | 'standalone' | 'custom' | 'builtin';
	plugin_name: string | null;
	tool_count: number;
	total_calls: number;
	session_count: number;
	main_calls: number;
	subagent_calls: number;
	first_used: string | null;
	last_used: string | null;
	tools: McpToolSummary[];
}

/**
 * Overview of all MCP servers and tools.
 */
export interface McpToolsOverview {
	total_servers: number;
	total_tools: number;
	total_calls: number;
	total_sessions: number;
	servers: McpServer[];
}

/**
 * Daily usage data point for an MCP server.
 */
export interface McpServerTrend {
	date: string;
	calls: number;
	sessions: number;
	main_calls?: number;
	subagent_calls?: number;
}

/**
 * Session summary returned by MCP tools endpoints.
 */
export interface McpSessionSummary {
	ended_by?: EndedBy | null;
	ended_resets_at?: string | null;
	limit_hit_count?: number;
	uuid: string;
	slug: string | null;
	project_encoded_name: string | null;
	project_display_name?: string;
	message_count: number;
	start_time: string | null;
	end_time: string | null;
	duration_seconds: number | null;
	models_used: string[];
	subagent_count: number;
	initial_prompt: string | null;
	git_branches: string[];
	session_titles: string[];
	session_name?: string | null;
	tool_source?: 'main' | 'subagent' | 'both';
	subagent_agent_ids?: string[];
	invocation_sources?: string[];
}

/**
 * Detailed MCP server info with trend and session list.
 */
export interface McpServerDetail extends McpServer {
	trend: McpServerTrend[];
	sessions: McpSessionSummary[];
	sessions_total: number;
}

/**
 * Detailed stats for a single MCP tool.
 */
export interface McpToolDetail {
	name: string;
	full_name: string;
	server_name: string;
	server_display_name: string;
	source: 'plugin' | 'standalone' | 'builtin';
	plugin_name: string | null;
	calls: number;
	main_calls: number;
	subagent_calls: number;
	session_count: number;
	first_used: string | null;
	last_used: string | null;
	trend: McpServerTrend[];
	sessions: McpSessionSummary[];
	sessions_total: number;
}

// ============================================================================
// Skill Detail Types
// ============================================================================

export interface SkillTrendItem {
	date: string;
	calls: number;
	sessions: number;
}

export interface SkillDetailResponse {
	name: string;
	description: string | null;
	content: string | null;
	is_plugin: boolean;
	plugin: string | null;
	file_path: string | null;
	calls: number;
	main_calls: number;
	subagent_calls: number;
	manual_calls: number;
	auto_calls: number;
	mentioned_calls: number;
	command_triggered_calls?: number;
	category?: SkillCategory;
	mention_session_count: number;
	session_count: number;
	first_used: string | null;
	last_used: string | null;
	trend: SkillTrendItem[];
	sessions: McpSessionSummary[];
	sessions_total: number;
}

// ============================================================================
// Hook Types
// ============================================================================

export interface HookRegistration {
	event_type: string;
	source_type: 'global' | 'project' | 'plugin';
	source_name: string;
	source_id: string;
	plugin_id?: string | null;
	description?: string | null;
	matcher: string;
	command: string;
	script_filename?: string | null;
	script_language: string;
	timeout_seconds?: number | null;
	can_block: boolean;
}

export interface HookScript {
	filename: string;
	full_path?: string | null;
	language: string;
	source_name: string;
	event_types: string[];
	registrations: number;
	is_symlink: boolean;
	symlink_target?: string | null;
}

export interface HookSource {
	source_type: string;
	source_name: string;
	source_id: string;
	plugin_id?: string | null;
	scripts: HookScript[];
	total_registrations: number;
	event_types_covered: string[];
	blocking_hooks_count: number;
}

export interface HookEventSummary {
	event_type: string;
	phase: string;
	can_block: boolean;
	description: string;
	total_registrations: number;
	sources: string[];
	registrations: HookRegistration[];
}

export interface HookFieldInfo {
	name: string;
	type: string;
	required: boolean;
	description?: string | null;
}

export interface HookEventSchema {
	input_fields: HookFieldInfo[];
	output_fields: HookFieldInfo[];
	base_fields: HookFieldInfo[];
}

export interface HooksOverview {
	sources: HookSource[];
	event_summaries: HookEventSummary[];
	registrations: HookRegistration[];
	stats: {
		total_sources: number;
		total_registrations: number;
		blocking_hooks: number;
	};
}

export interface HookEventDetail {
	event: HookEventSummary;
	schema_info?: HookEventSchema | null;
	related_events: Array<{
		event_type: string;
		phase: string;
		can_block: boolean;
		description: string;
		position: string;
	}>;
}

export interface HookSourceDetail {
	source: HookSource;
	scripts: HookScript[];
	coverage_matrix: Record<string, boolean>;
}

export interface HookScriptDetail {
	script: HookScript;
	source_type: string;
	content: string | null;
	size_bytes: number | null;
	modified_at: string | null;
	line_count: number | null;
	error: string | null;
}

// ============================================
// Tickets (session ↔ ticket linking)
// ============================================

export type TicketProvider = 'linear' | 'jira' | 'github';
export type TicketLinkSource = 'branch' | 'slash_command' | 'dashboard';

export interface Ticket {
	id: number;
	provider: TicketProvider;
	external_key: string;
	url: string;
	title: string | null;
	status: string | null;
	metadata_json: string | null;
	metadata_updated_at: string | null;
	first_seen_at: string;
}

export interface SessionTicketLink {
	id: number;
	session_uuid: string;
	session_slug: string | null;
	ticket_id: number;
	link_source: TicketLinkSource;
	linked_at: string;
}

/** Row returned from GET /sessions/{uuid}/tickets — ticket fields plus link metadata inline. */
export interface SessionTicketRow extends Ticket {
	link_id: number;
	link_source: TicketLinkSource;
	linked_at: string;
	session_slug: string | null;
}

/** Live-session metadata attached to ticket-detail session rows when the
 * session is currently active (not yet in the indexed `sessions` table).
 * See api/services/ticket_session_enrichment.py. */
export interface LiveSessionMeta {
	status: LiveSessionState;
	started_at: string | null;
	last_updated: string | null;
	cwd: string | null;
}

/** Row returned from GET /tickets/{provider}/{external_key}/sessions —
 * a session_tickets join with sessions (LEFT JOIN), enriched with live
 * data when the indexed `sessions` row doesn't exist yet. */
export interface TicketDetailSessionRow {
	link_id: number;
	session_uuid: string;
	session_slug: string | null;
	link_source: TicketLinkSource;
	linked_at: string;
	sessions_slug: string | null;
	project_encoded_name: string | null;
	start_time: string | null;
	end_time: string | null;
	initial_prompt: string | null;
	live: LiveSessionMeta | null;
}

/** Row returned from GET /tickets — ticket fields plus aggregate counts. */
export interface TicketListItem {
	id: number;
	provider: TicketProvider;
	external_key: string;
	url: string;
	title: string | null;
	status: string | null;
	first_seen_at: string;
	metadata_updated_at: string | null;
	session_count: number;
	last_linked_at: string | null;
}

export interface CreateLinkRequest {
	ref: string;
	provider?: TicketProvider;
	url?: string;
	session_slug?: string;
	source: TicketLinkSource;
}

export interface CreateLinkResponse {
	link: SessionTicketLink;
	ticket: Ticket;
}

// ============================================
// Background Shells (v13)
// ============================================

export type ShellToolName = 'Bash' | 'Monitor' | 'Manual';
export type ShellTerminationReason = 'kill' | 'natural' | 'timeout' | 'session_end';
export type ShellStatusFilter = 'running' | 'closed';

/** One BashOutput poll against a parent background shell. */
export interface ShellPoll {
	id: number;
	shell_row_id: number;
	polled_at: string;
	filter_pattern: string | null;
	output_bytes: number;
	output_excerpt: string | null;
	output_truncated: 0 | 1;
	tool_use_id: string;
}

/** A single background shell or Monitor process. polls is empty in list views. */
export interface BackgroundShell {
	id: number;
	session_uuid: string;
	tool_use_id: string;
	shell_id: string | null;
	tool_name: ShellToolName;
	command: string;
	command_truncated: 0 | 1;
	description: string | null;
	is_persistent: 0 | 1;
	timeout_ms: number | null;
	spawned_at: string;
	terminated_at: string | null;
	terminated_by: ShellTerminationReason | null;
	exit_code: number | null;
	poll_count: number;
	total_output_bytes: number;
	last_output_at: string | null;
	spawn_message_uuid: string | null;
	polls?: ShellPoll[];
	// Present on /shells global list rows only:
	project_encoded_name?: string;
	session_slug?: string | null;
	project_display_name?: string | null;
}

export interface ShellsListResponse {
	shells: BackgroundShell[];
	count: number;
	session_uuid?: string;
}

export interface ShellsProjectRollupRow {
	project_encoded_name: string;
	project_display_name: string | null;
	shell_count: number;
	running_count: number;
	total_output_bytes: number;
}

export interface ShellsProjectRollupResponse {
	projects: ShellsProjectRollupRow[];
	count: number;
}

// ============================================
// Cron (v13)
// ============================================

export type CronDeletionReason = 'CronDelete' | 'session_end' | 'expiry' | 'unknown';
export type CronStateTriggerEvent = 'CronCreate' | 'CronDelete' | 'CronList' | 'session_start';
export type CronFireInferenceSource = 'jsonl' | 'hook';

/** A scheduled cron job created via CronCreate. */
export interface CronJob {
	id: number;
	session_uuid: string;
	tool_use_id: string;
	cron_id: string | null;
	cron_expression: string;
	prompt: string;
	recurring: 0 | 1;
	created_at: string;
	deleted_at: string | null;
	deleted_via: CronDeletionReason | null;
	ttl_expires_at: string;
	create_message_uuid: string | null;
	fires?: CronFire[];
	latest_state?: CronStateSnapshot | null;
	// Present on /cron global list rows:
	project_encoded_name?: string;
	session_slug?: string | null;
	project_display_name?: string | null;
}

/** A single inferred fire of a cron job. Derived on read; never persisted. */
export interface CronFire {
	fired_at: string;
	triggering_message_uuid: string | null;
	inference_confidence: number;
	inference_source: CronFireInferenceSource;
	outcome_excerpt: string | null;
}

/** Snapshot of Claude's in-memory cron table — written by the optional hook. */
export interface CronStateSnapshot {
	id: number;
	session_uuid: string;
	captured_at: string;
	trigger_event: CronStateTriggerEvent;
	payload_json: string;
}

export interface CronListResponse {
	jobs: CronJob[];
	count: number;
	session_uuid?: string;
}

export interface CronProjectRollupRow {
	project_encoded_name: string;
	project_display_name: string | null;
	cron_count: number;
	active_count: number;
}

export interface CronProjectRollupResponse {
	projects: CronProjectRollupRow[];
	count: number;
}

// ============================================
// Works (read from local-agent, never written by karma)
// ============================================

/** A session karma has indexed, for linking. */
export interface WorkSessionRef {
	uuid: string;
	project_encoded_name: string | null;
	title: string | null;
}

/** One stage a branch has reached on its way to main */
export interface WorkStage {
	/** branch | pr | dev | main */
	stage: string;
	at: string;
	/** reached | first_seen | latest_commit */
	at_kind: string;
	/** No longer on its delivery branch */
	lost: boolean;
}

export interface WorkCommit {
	/** "repo:sha:ticket", unique within a Work */
	id: string;
	repo: string;
	sha: string;
	at: string;
	subject: string;
	ticket: string;
	branches: string[];
	/** Set on a copy onto a delivery branch */
	copied_from: string;
	/** here | gone | rewritten | other */
	found: string;
	raw_found: string;
	/** output | moment | timing | none | other */
	way: string;
	raw_way: string;
	/** Session id; empty when none */
	session: string;
	/** That session's name, when the record gives one */
	who: string;
}

export interface WorkSession {
	id: string;
	name: string;
	/** lead | agent | named | took_lead | commit | other */
	how: string;
	raw_how: string;
	/** An agent's repo */
	repo: string;
	replaced_at: string;
	reads_decisions: boolean;
	leads: boolean;
	/** Copies left out */
	commits: number;
	/** How many of those are credited by timing */
	timing: number;
	ref: WorkSessionRef | null;
}

export interface RepoCredit {
	repo: string;
	session: string;
	who: string;
	/** Copies left out */
	commits: number;
	timing: number;
	last_at: string;
}

/** A branch that is no longer a live branch of its ticket */
export interface WorkKeptBranch {
	name: string;
	repo: string;
	pr: string;
	/** gone | history | origin (a counting branch that is only on origin) */
	mark: 'gone' | 'history' | 'origin';
	gone_at: string;
	stages: WorkStage[];
}

export interface DroppedTicket {
	key: string;
	repo: string;
	title: string;
	reached: string;
}

/** A hand-back id found on a delivery branch */
export interface TaskProof {
	/** The id as the hand-back wrote it */
	names: string;
	/** The delivery branch it was found on */
	branch: string;
	at: string;
	who: string;
	way: string;
	/** The credited session's id; empty when none */
	session: string;
	raw_way: string;
}

export interface WorkBranch {
	name: string;
	/** The repo the branch lives in; a linked branch can be in another repo than its ticket */
	repo: string;
	/** Worktree path and its state, e.g. "~/repo-wt (clean)", or a note such as "no such branch in worker"; may be empty */
	where: string;
	/** e.g. "PR #14 open"; may be empty */
	pr: string;
	/** Linked to the ticket by hand rather than found by its name */
	linked: boolean;
	stages: WorkStage[];
}

/** A branch linked to a ticket by hand */
export interface WorkLink {
	repo: string;
	branch: string;
}

export interface WorkTicket {
	key: string;
	repo: string;
	title: string;
	status: string;
	branches: WorkBranch[];
	links: WorkLink[];
	/** Set when karma already knows this ticket */
	karma_ticket: { provider: string; external_key: string } | null;
	/** The Work was read but this ticket's stages are not known */
	unread: boolean;
	/** The furthest stage reached: empty, branch, pr, dev or main */
	reached: string;
	stages: WorkStage[];
	/** Branches that are gone, only in history, or only on origin; `branches` holds the live ones */
	kept_branches: WorkKeptBranch[];
	/** Newest first, copies included, at most ten */
	commits: WorkCommit[];
	/** All of the ticket's commits, copies included */
	commit_count: number;
}

/** One step of a peer's routine; `on` and `since` say what a waiting step waits on */
export interface RoutineStep {
	name: string;
	state: string;
	count: number;
	at: string;
	on: string;
	since: string;
}

export interface WorkPeer {
	repo: string;
	name: string;
	bg_id: string;
	session_id: string;
	state: string;
	/** What a blocked peer waits on */
	needs: string;
	/** First line of the last [ASK] or [TASK] another session sent it; empty when none, or from an older local-agent */
	asked: string;
	asked_by: string;
	/** ISO time, UTC */
	asked_at: string;
	/** First line of its reply; empty while it has not replied */
	replied: string;
	replied_at: string;
	/** How many tasks the peer was sent, and how many it answered */
	tasks: number;
	answered: number;
	/** What the peer is doing now, and since when (ISO time, UTC) */
	doing: string;
	since: string;
	routine: RoutineStep[];
	session: WorkSessionRef | null;
}

/** What is wrong now, and what will be true when the Work is done */
export interface WorkBrief {
	before: string;
	after: string;
	at: string;
}

/** The repo a part hands its output to, and what that output is */
export interface WorkFeed {
	repo: string;
	label: string;
}

export interface WorkPart {
	repo: string;
	part: string;
	feeds: WorkFeed[];
}

/** A labelled part of a reply that has no field of its own */
export interface TaskExtra {
	label: string;
	text: string;
}

/** One request from the lead to a peer and what came back; the raw texts are served apart */
export interface WorkTask {
	id: string;
	repo: string;
	ticket: string;
	asked_by: string;
	asked_at: string;
	answered_at: string;
	title: string;
	goal: string;
	need: string;
	outcome: string;
	changed: string;
	tests: string;
	committed: string;
	not_verified: string;
	/** What the peer handed back to the user; empty when nothing */
	ready_for_you: string;
	/** "TASK" or "ASK" */
	tag: string;
	grounding: string;
	/** The session that answered */
	session: string;
	/** Set when karma has indexed that session */
	session_ref: WorkSessionRef | null;
	extra: TaskExtra[];
	/** Lines of the reply that leave a choice with the user */
	open: string[];
	/** local-agent cut the raw text it kept */
	cut: boolean;
	has_text: boolean;
	proofs: TaskProof[];
}

export interface WorkDecision {
	id: string;
	/** choice | approval | dev_action | rule | agreement | design_call | other */
	kind: string;
	/** The kind as recorded, when it is not one karma knows */
	raw_kind: string;
	who: string;
	at: string;
	repo: string;
	ticket: string;
	task: string;
	files: string[];
	question: string;
	text: string;
	replaces: string;
	session: string;
	/** local-agent read it from a transcript rather than being told */
	derived: boolean;
}

export interface WorkStepRec {
	id: string;
	/** action | decision | approval | merge | message | handoff | check | other */
	kind: string;
	raw_kind: string;
	repo: string;
	ticket: string;
	to_repo: string;
	/** peer | lead | user | person | other */
	owner_kind: string;
	owner_name: string;
	raw_owner: string;
	/** proposed | approved | claimed | done | proven | other */
	state: string;
	raw_state: string;
	after: string[];
	text: string;
	evidence: string;
	/** The last state change */
	at: string;
	added_at: string;
	recipient: string;
	draft: string;
	/** The command that approves the step */
	command: string;
	/** local-agent listed the step as one that can start now */
	ready: boolean;
	/** How the lead says it met a check, by whom and when; empty when nobody claimed it */
	claim_how: string;
	claim_by: string;
	claim_at: string;
}

export interface DevLogEntry {
	at: string;
	repo: string;
	text: string;
	step: string;
	tool: string;
}

/** One line of what the lead asks the user; a line that could not be read keeps its number */
export interface AskLine {
	n: number;
	sort: string;
	text: string;
	to: string;
	draft: string;
	/** The lead's own pick, and why */
	pick: string;
	pick_why: string;
	first_at: string;
	read: boolean;
}

export interface WorkAsks {
	at: string;
	session: string;
	wrapped: boolean;
	lines: AskLine[];
}

export interface WorkRule {
	id: string;
	who: string;
	at: string;
	text: string;
}

/** A plan written after the last wrap-up */
export interface NewerPlan {
	at: string;
	who: string;
	next: string[];
}

/** Where the last session left the Work */
export interface WorkHandover {
	present: boolean;
	wrapped: boolean;
	at: string;
	session: string;
	who: string;
	went_on: string;
	next: string[];
	newer: NewerPlan | null;
	rules: WorkRule[];
}

export interface WorkAssumption {
	key: string;
	handle: string;
	author: string;
	text: string;
	/** What the assumption said before it was corrected */
	was: string;
	/** not checked | checked | corrected | dropped | other */
	state: string;
	raw_state: string;
	how: string;
	at: string;
}

export interface FlagLine {
	kind: string;
	text: string;
}

export interface WorkFlags {
	lines: FlagLine[];
	not_read: string[];
}

export interface Work {
	key: string;
	title: string;
	url: string;
	/** The lead session's name; it can change, so links use lead_session */
	lead: string;
	lead_session: string;
	/** idle | busy | not running | state unknown; null when local-agent did not join it */
	lead_state: string | null;
	opened: string;
	closed: string;
	tickets: WorkTicket[];
	peers: WorkPeer[];
	/** null when the record has no brief */
	brief: WorkBrief | null;
	parts: WorkPart[];
	tasks: WorkTask[];
	decisions: WorkDecision[];
	steps: WorkStepRec[];
	dev_log: DevLogEntry[];
	/** False when local-agent did not say which steps are next, so no step is marked ready */
	next_known: boolean;
	/** What in the record could not be read */
	problems: string[];
	lead_session_ref: WorkSessionRef | null;
	/** kept | older | none: how much of the commit record was read; counts are exact only when kept */
	read: 'kept' | 'older' | 'none';
	sessions: WorkSession[];
	/** Commits whose session is not known */
	unknown_commits: number;
	repo_credits: RepoCredit[];
	dropped: DroppedTicket[];
	/** The newest commit of each repo, copies included */
	repo_last: WorkCommit[];
	lead_busy: boolean;
	/** null when the record does not say */
	lead_reads_decisions: boolean | null;
	/** null when the record holds no block of questions, handover or flags */
	asks: WorkAsks | null;
	handover: WorkHandover | null;
	assumptions: WorkAssumption[];
	flags: WorkFlags | null;
	/** Where Continue opens a terminal, and whether it may */
	lead_cwd: string;
	can_continue: boolean;
	continue_why: string;
}

export interface WorksResponse {
	works: Work[];
	/** "local-agent" for the joined view, "records" when only the record files were read */
	source: 'local-agent' | 'records';
	detail: string | null;
	fetched_at: string;
}

export interface AgentActivity {
	agent_id: string;
	name: string;
	type: string;
	description: string;
	status: string;
	started_at: string;
	completed_at: string;
	doing: string;
}

export interface WaitingFor {
	kind: 'question' | 'plan' | 'permission';
	text: string;
}

export interface SessionActivity {
	session_id: string;
	status: string;
	updated_at: string;
	waiting: WaitingFor | null;
	doing: string;
	agents: AgentActivity[];
}

export interface WorkActivity {
	key: string;
	at: string;
	sessions: SessionActivity[];
}

export interface DiaryLeft {
	kind: string;
	what: string;
	remedy: string;
}

export interface DiaryFact {
	kind: string;
	at: string;
	text: string;
	ok: boolean | null;
	url: string;
}

export interface WorkDiary {
	read: boolean;
	reason: string;
	flags: string[];
	left: DiaryLeft[];
	done: DiaryFact[];
	last: DiaryFact | null;
}

export interface WorkContinueResult {
	ok: boolean;
	action: 'focused' | 'launched' | 'waiting' | 'failed';
	method: string;
	detail: string;
}
