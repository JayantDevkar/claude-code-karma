import { describe, it, expect } from 'vitest';
import type { LiveSessionSummary } from '$lib/api-types';
import { getProjectDisplayName, liveBreakdown } from '$lib/utils/live-session-display';

const withCwd = (cwd: string) => ({ cwd }) as LiveSessionSummary;

describe('getProjectDisplayName', () => {
	it('names a Windows cwd by its folder, not the whole path', () => {
		expect(getProjectDisplayName(withCwd('C:\\Users\\me\\ClaudKarma'))).toBe('ClaudKarma');
	});

	it('uses the parent folder for a nested Windows subdir', () => {
		expect(getProjectDisplayName(withCwd('C:\\Users\\me\\ClaudKarma\\frontend'))).toBe(
			'ClaudKarma'
		);
	});
});

describe('liveBreakdown', () => {
	const withStatus = (status: LiveSessionSummary['status']) => ({ status }) as LiveSessionSummary;

	it('names every state in one order and skips empty ones', () => {
		const sessions = (['stale', 'idle', 'starting', 'active', 'waiting', 'stale'] as const).map(
			withStatus
		);
		expect(liveBreakdown(sessions)).toBe('2 active, 1 waiting, 1 idle, 2 stale');
	});

	it('is empty for no sessions', () => {
		expect(liveBreakdown([])).toBe('');
	});
});
