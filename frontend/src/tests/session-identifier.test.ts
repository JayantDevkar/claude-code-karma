import { describe, it, expect } from 'vitest';
import { getSessionDisplayLabel } from '$lib/utils/sessionIdentifier';

const UUID = '0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d';

describe('getSessionDisplayLabel', () => {
	it('drops a slug tail that only repeats the session id', () => {
		expect(getSessionDisplayLabel(UUID, `brave-quiet-otter-of-${UUID}`)).toBe(
			'brave-quiet-otter'
		);
	});

	it('keeps an ordinary slug and falls back to the id prefix', () => {
		expect(getSessionDisplayLabel(UUID, 'calm-blue-fox')).toBe('calm-blue-fox');
		expect(getSessionDisplayLabel(UUID, null)).toBe('0a1b2c3d-4e5');
	});
});
