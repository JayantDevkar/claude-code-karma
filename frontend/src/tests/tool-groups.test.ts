import { describe, expect, it } from 'vitest';
import { sourceLabel, toolRows, toolSources } from '$lib/utils/tool-groups';

describe('sourceLabel', () => {
	it('names a server the way people say it', () => {
		expect(sourceLabel('plugin_playwright_playwright')).toBe('playwright');
		expect(sourceLabel('plugin_dashboard-design_uxkin')).toBe('uxkin');
		expect(sourceLabel('claude_ai_Gmail')).toBe('Gmail');
		expect(sourceLabel('claude_ai_Claude_Docs')).toBe('Claude Docs');
		expect(sourceLabel('github')).toBe('github');
	});
});

describe('toolRows and toolSources', () => {
	const rows = toolRows([
		{ tool_name: 'Read', count: 41 },
		{ tool_name: 'mcp__github__list_pull_requests', count: 68 },
		{ tool_name: 'Bash', count: 67 },
		{ tool_name: 'mcp__github__get_pull_request', count: 3 },
		{ tool_name: 'mcp__plugin_slack_slack__slack_read_channel', count: 5 }
	]);

	it('sorts by use and reads MCP names short, with their source', () => {
		expect(rows.map((r) => [r.label, r.source, r.count])).toEqual([
			['list_pull_requests', 'github', 68],
			['Bash', 'Built-in', 67],
			['Read', 'Built-in', 41],
			['slack_read_channel', 'slack', 5],
			['get_pull_request', 'github', 3]
		]);
	});

	it('groups by source with totals, the busiest first', () => {
		expect(toolSources(rows).map((s) => [s.source, s.tools.length, s.calls])).toEqual([
			['Built-in', 2, 108],
			['github', 2, 71],
			['slack', 1, 5]
		]);
	});
});
