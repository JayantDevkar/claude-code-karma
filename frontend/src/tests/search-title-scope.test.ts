import { describe, it, expect } from 'vitest';
import type { SessionSummary } from '$lib/api-types';
import {
	filterSessionsByQuery,
	filterSessionsByTokens,
	paramToTokens,
	tokensToApiSearch,
	tokensToParam
} from '$lib/search';

const session = (uuid: string, over: Partial<SessionSummary> = {}) =>
	({ uuid, slug: '', git_branches: [], models_used: [], ...over }) as SessionSummary;

const named = session('aaaa1111', { session_name: 'Billing fix' });
const titled = session('bbbb2222', { session_titles: ['Billing report'] });
const unnamed = session('cccc3333', { session_name: null, initial_prompt: 'billing prompt' });
const all = [named, titled, unnamed];

const TITLES = { titles: true, prompts: false };
const PROMPTS = { titles: false, prompts: true };

describe('session search by user-given name', () => {
	it('matches the name under the titles scope', () => {
		expect(filterSessionsByTokens(all, ['billing'], TITLES)).toEqual([named, titled]);
		expect(filterSessionsByQuery(all, 'billing', TITLES)).toEqual([named, titled]);
	});

	it('leaves the name out of the prompts scope', () => {
		expect(filterSessionsByTokens(all, ['billing'], PROMPTS)).toEqual([unnamed]);
		expect(filterSessionsByQuery(all, 'billing', PROMPTS)).toEqual([unnamed]);
	});

	it('needs every token, across name and titles', () => {
		const both = session('dddd4444', { session_name: 'Billing', session_titles: ['Tax run'] });
		expect(filterSessionsByTokens([both, named], ['billing', 'tax'], TITLES)).toEqual([both]);
	});
});

describe('search value for the API', () => {
	it('is plain text, since the API does not decode tokens', () => {
		const tokens = ['billing export', 'api/auth', 'café'];
		expect(tokensToApiSearch(paramToTokens(tokensToParam(tokens)))).toBe(
			'billing export,api/auth,café'
		);
	});
});
