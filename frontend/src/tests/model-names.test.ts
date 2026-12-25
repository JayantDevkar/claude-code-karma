import { describe, expect, it } from 'vitest';
import {
	agentModels,
	countModels,
	getModelColor,
	getModelDisplayName
} from '$lib/utils/model-names';

describe('getModelDisplayName', () => {
	it.each([
		['claude-opus-5-5', 'Opus 5.5'],
		['claude-fable-5-2', 'Fable 5.2'],
		['claude-haiku-5-5', 'Haiku 5.5'],
		['claude-sonnet-4-5-20250929', 'Sonnet 4.5'],
		['claude-opus-4-20250514', 'Opus 4'],
		['claude-3-5-sonnet-20241022', 'Sonnet 3.5'],
		['claude-3-opus-20240229', 'Opus 3'],
		['us.anthropic.claude-opus-4-6-v1:0', 'Opus 4.6'],
		['claude-sonnet-5-6[1m]', 'Sonnet 5.6'],
		['claude-newfamily-7-1', 'Newfamily 7.1'],
		['opus', 'Opus'],
		['gpt-4', 'gpt 4']
	])('reads %s as %s', (id, name) => {
		expect(getModelDisplayName(id)).toBe(name);
	});
});

describe('getModelColor', () => {
	it('follows the first model', () => {
		expect(getModelColor(['claude-fable-5-1', 'claude-opus-5-5'])).toBe('fable');
		expect(getModelColor(['gpt-4'])).toBe('default');
		expect(getModelColor([])).toBe('default');
	});
});

describe('agentModels', () => {
	it('prefers what ran over what was asked for', () => {
		expect(agentModels({ model: 'sonnet', models_used: ['claude-opus-5-5'] })).toEqual([
			'claude-opus-5-5'
		]);
	});

	it('falls back to the asked model, and never shows "inherit"', () => {
		expect(agentModels({ model: 'sonnet', models_used: [] })).toEqual(['sonnet']);
		expect(agentModels({ model: 'inherit' })).toEqual([]);
		expect(agentModels({})).toEqual([]);
	});
});

describe('countModels', () => {
	it('counts agents by the model they mostly ran on', () => {
		expect(
			countModels([
				{ models_used: ['claude-sonnet-5-6'] },
				{ models_used: ['claude-opus-5-6', 'claude-sonnet-5-6'] },
				{ models_used: ['claude-opus-5-6'] },
				{}
			])
		).toEqual([
			{ model: 'claude-opus-5-6', count: 2 },
			{ model: 'claude-sonnet-5-6', count: 1 }
		]);
	});
});
