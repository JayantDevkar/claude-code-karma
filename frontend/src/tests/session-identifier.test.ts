import { describe, expect, it } from 'vitest';
import { displaySlug, getSessionPathSegment } from '$lib/utils/sessionIdentifier';

const UUID = '0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d';
const LONG = `brave-quiet-otter-of-${UUID}`;

describe('getSessionPathSegment', () => {
	it('links with the whole slug, which the lookup matches exactly', () => {
		expect(getSessionPathSegment(UUID, LONG)).toBe(LONG);
		expect(getSessionPathSegment(UUID, 'old-slug', LONG)).toBe(LONG);
	});

	it('falls back to an id prefix', () => {
		expect(getSessionPathSegment(UUID, null)).toBe('0a1b2c3d-4e5');
	});
});

describe('displaySlug', () => {
	it('drops a tail that repeats the id, for reading only', () => {
		expect(displaySlug(LONG)).toBe('brave-quiet-otter');
		expect(displaySlug('calm-blue-fox')).toBe('calm-blue-fox');
	});
});
