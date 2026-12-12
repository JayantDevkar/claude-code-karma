import { describe, expect, it } from 'vitest';
import { fullResultCache, resultSize, resultView } from '$lib/utils/tool-result';

describe('resultView', () => {
	it('keeps plain output as text', () => {
		expect(resultView('total 8\ndrwxr-xr-x')).toEqual({
			kind: 'text',
			text: 'total 8\ndrwxr-xr-x'
		});
	});

	it('keeps text that only looks like JSON', () => {
		expect(resultView("{'type': 'text'}").kind).toBe('text');
		expect(resultView('{"a":1}\n{"b":2}').kind).toBe('text');
		expect(resultView('{"a":1}\n{"b":2}\n{"c":3}\n{"d":4}\n{"e":5}').kind).toBe('text');
	});

	it('shows an object as fields: multi-line strings and nested values as blocks', () => {
		const view = resultView(
			JSON.stringify({
				title: 'Export',
				body: '## Goal\nShip it',
				id: 7,
				labels: [{ name: 'api' }]
			})
		);
		expect(view).toEqual({
			kind: 'fields',
			trailing: '',
			fields: [
				{ key: 'title', value: 'Export', block: false, code: false },
				{ key: 'body', value: '## Goal\nShip it', block: true, code: false },
				{ key: 'id', value: '7', block: false, code: false },
				{
					key: 'labels',
					value: '[\n  {\n    "name": "api"\n  }\n]',
					block: true,
					code: true
				}
			]
		});
	});

	it('reads JSON followed by a line the shell added', () => {
		const view = resultView('{"state":"OPEN"}\nShell cwd was reset to /repo');
		expect(view).toEqual({
			kind: 'fields',
			trailing: 'Shell cwd was reset to /repo',
			fields: [{ key: 'state', value: 'OPEN', block: false, code: false }]
		});
	});

	it('pretty-prints arrays', () => {
		expect(resultView('[1,2]')).toEqual({
			kind: 'json',
			text: '[\n  1,\n  2\n]',
			trailing: ''
		});
	});
});

describe('resultSize', () => {
	it('says characters, KB or MB', () => {
		expect(resultSize(820)).toBe('820 characters');
		expect(resultSize(12_800)).toBe('13 KB');
		expect(resultSize(1_500_000)).toBe('1.4 MB');
	});
});

describe('fullResultCache', () => {
	it('keeps the 50 most recent results', () => {
		for (let i = 0; i < 51; i++) fullResultCache.set(`s/${i}`, String(i));
		expect(fullResultCache.get('s/0')).toBeUndefined();
		expect(fullResultCache.get('s/50')).toBe('50');
	});
});
