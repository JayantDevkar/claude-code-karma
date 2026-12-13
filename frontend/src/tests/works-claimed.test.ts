import { describe, expect, it } from 'vitest';
import { stepStatus } from '$lib/utils/works-view';
import { KEPT } from './fixtures/works-chain';

const [, , , check] = KEPT.steps;

describe('a claimed step', () => {
	it('a claimed check, a claimed hand-off and a claimed plain step each read "Claimed"', () => {
		const claimed = { state: 'claimed', claim_how: 'Opened the sample file', claim_by: 'lead' };
		for (const kind of ['check', 'handoff', 'action']) {
			expect(stepStatus({ ...check, ...claimed, kind })).toEqual({
				label: 'Claimed',
				tone: 'idle'
			});
		}
	});
});
