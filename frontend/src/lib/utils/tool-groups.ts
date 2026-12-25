import { parseMcpTool } from '$lib/utils/mcp';

export const BUILT_IN = 'Built-in';

export interface ToolRow {
	/** The raw tool name, e.g. mcp__plugin_slack_slack__slack_read_channel */
	name: string;
	/** The name people read, e.g. slack_read_channel */
	label: string;
	/** Where the tool comes from: Built-in, or the MCP server, e.g. slack */
	source: string;
	count: number;
}

export interface ToolSource {
	source: string;
	tools: ToolRow[];
	calls: number;
}

/** "plugin_playwright_playwright" → "playwright", "claude_ai_Claude_Docs" → "Claude Docs", "github" stays */
export function sourceLabel(server: string): string {
	if (server.startsWith('plugin_')) {
		const rest = server.slice('plugin_'.length);
		const cut = rest.indexOf('_');
		return cut >= 0 ? rest.slice(cut + 1) : rest;
	}
	if (server.startsWith('claude_ai_'))
		return server.slice('claude_ai_'.length).replace(/_/g, ' ');
	return server;
}

/** Every tool with its readable name and source, most used first */
export function toolRows(tools: { tool_name: string; count: number }[]): ToolRow[] {
	return tools
		.map((t) => {
			const mcp = parseMcpTool(t.tool_name);
			return {
				name: t.tool_name,
				label: mcp ? mcp.shortName : t.tool_name,
				source: mcp ? sourceLabel(mcp.server) : BUILT_IN,
				count: t.count
			};
		})
		.toSorted((a, b) => b.count - a.count || a.label.localeCompare(b.label));
}

/** The rows grouped by source, the busiest source first */
export function toolSources(rows: ToolRow[]): ToolSource[] {
	const bySource = new Map<string, ToolRow[]>();
	for (const row of rows) bySource.set(row.source, [...(bySource.get(row.source) ?? []), row]);
	return [...bySource.entries()]
		.map(([source, tools]) => ({
			source,
			tools,
			calls: tools.reduce((n, t) => n + t.count, 0)
		}))
		.toSorted((a, b) => b.calls - a.calls);
}
