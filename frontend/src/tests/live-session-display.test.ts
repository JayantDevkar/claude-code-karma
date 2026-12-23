import { describe, it, expect } from 'vitest';
import type { LiveSessionSummary } from '$lib/api-types';
import {
	getDisplayName,
	getProjectDisplayName,
	getSessionUrl
} from '$lib/utils/live-session-display';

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

const live = (over: Partial<LiveSessionSummary>) =>
	({
		session_id: '0b6f2c1e-5d4a-4c8e-9f3b-7a1d2e3f4a5b',
		project_encoded_name: '-Users-me-repo',
		slug: null,
		...over
	}) as LiveSessionSummary;

describe('getDisplayName', () => {
	it('puts the user-given name before slug and id', () => {
		expect(getDisplayName(live({ session_name: 'billing fix', slug: 'calm-fox' }))).toBe(
			'billing fix'
		);
	});

	it('falls back to slug, then the id prefix', () => {
		expect(getDisplayName(live({ session_name: null, slug: 'calm-fox' }))).toBe('calm-fox');
		expect(getDisplayName(live({}))).toBe('0b6f2c1e');
	});
});

describe('getSessionUrl', () => {
	it('never carries the user-given name', () => {
		const session_name = 'billing / fix';
		expect(getSessionUrl(live({ session_name, slug: 'calm-fox' }))).toBe(
			'/projects/-Users-me-repo/calm-fox'
		);
		expect(getSessionUrl(live({ session_name }), 'timeline')).toBe(
			'/projects/-Users-me-repo/0b6f2c1e?tab=timeline'
		);
	});
});
