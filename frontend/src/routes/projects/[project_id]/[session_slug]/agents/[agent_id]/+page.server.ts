import type { SubagentSessionDetail, ToolUsage, Task, LiveSessionSummary } from '$lib/api-types';
import { API_BASE } from '$lib/config';
import { safeFetch, fetchWithFallback } from '$lib/utils/api-fetch';
import { getAgentFullName } from '$lib/utils/agent-identity';
import { getSessionDisplayName } from '$lib/utils';
import { joinTitle } from '$lib/page-title';

interface SessionLookupResult {
	uuid: string;
	slug: string | null;
	session_name?: string | null;
	title?: string | null;
	project_encoded_name: string;
	project_path: string;
	message_count: number;
	start_time: string | null;
	end_time: string | null;
	initial_prompt: string | null;
	matched_by: 'slug' | 'uuid_prefix' | 'uuid';
}

export async function load({ params, fetch }) {
	const { project_id, session_slug, agent_id } = params;

	// Step 1: Use fast lookup endpoint to resolve slug/UUID to session UUID
	// This is ~350x faster than loading all sessions via /projects/{project_id}
	const lookupResult = await safeFetch<SessionLookupResult>(
		fetch,
		`${API_BASE}/projects/${project_id}/sessions/lookup?identifier=${encodeURIComponent(session_slug)}`
	);

	if (!lookupResult.ok) {
		return {
			agent: null,
			tools: [],
			tasks: [],
			project_id,
			session_slug,
			session_uuid: null,
			parent_session_slug: session_slug,
			project_path: null,
			title: 'Session not found',
			error: `Session not found: ${session_slug}`
		};
	}

	const sessionLookup = lookupResult.data;
	const sessionUuid = sessionLookup.uuid;
	const encodedName = sessionLookup.project_encoded_name;
	const parentName = getSessionDisplayName(
		sessionLookup.title ? [sessionLookup.title] : [],
		sessionLookup.slug ?? undefined,
		sessionUuid,
		undefined,
		sessionLookup.session_name,
		sessionLookup.initial_prompt
	);
	const agentBaseUrl = `${API_BASE}/agents/${encodedName}/${sessionUuid}/agents/${agent_id}`;

	// Step 2: Timeline and file activity load client-side when their tab opens (#135)
	const [liveSessionResult, agentResult, toolsData, tasksData] = await Promise.all([
		safeFetch<LiveSessionSummary>(fetch, `${API_BASE}/live-sessions/${sessionUuid}`),
		safeFetch<SubagentSessionDetail>(fetch, agentBaseUrl),
		fetchWithFallback<Array<{ tool_name: string; count: number }>>(
			fetch,
			`${agentBaseUrl}/tools`,
			[]
		),
		fetchWithFallback<Task[]>(fetch, `${agentBaseUrl}/tasks`, [])
	]);

	if (!agentResult.ok) {
		console.error('Failed to fetch agent:', agentResult.message);
		return {
			agent: null,
			tools: [],
			tasks: [],
			liveSession: null,
			project_id,
			session_slug,
			session_uuid: sessionUuid,
			parent_session_slug: parentName,
			project_path: sessionLookup.project_path,
			title: 'Agent not found',
			error: `Agent not found: ${agentResult.message}`
		};
	}

	// Transform tools from API format to component format
	const tools_used: ToolUsage[] = toolsData.map((t) => ({
		tool_name: t.tool_name,
		count: t.count
	}));

	return {
		agent: agentResult.data,
		title: joinTitle([getAgentFullName(agentResult.data), 'Subagent']),
		tools: tools_used,
		tasks: tasksData,
		liveSession: liveSessionResult.ok ? liveSessionResult.data : null,
		project_id,
		project_encoded_name: encodedName,
		session_slug,
		session_uuid: sessionUuid,
		parent_session_slug: parentName,
		project_path: sessionLookup.project_path,
		error: null
	};
}
