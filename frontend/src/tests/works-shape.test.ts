import { describe, expect, it } from 'vitest';
// GET /works for the API's kept fixture; api/tests/api/test_works.py checks it against the endpoint
import response from '../../../api/tests/fixtures/works_kept_served.json';
import { KEPT } from './fixtures/works-chain';

type Level = Record<string, unknown>;

const firstOf = (items: readonly unknown[], what: string): Level => {
	if (!items.length) throw new Error(`no ${what} to compare`);
	return items[0] as Level;
};

const list = (parent: Level, key: string): unknown[] => {
	const value = parent[key];
	if (!Array.isArray(value)) throw new Error(`${key} is not a list`);
	return value;
};

const part = (parent: Level, key: string): Level => {
	const value = parent[key];
	if (!value || typeof value !== 'object' || Array.isArray(value))
		throw new Error(`${key} is not an object`);
	return value as Level;
};

/** One entry of each level the page reads: the first of its kind anywhere in the Work */
function levels(work: Level): [string, Level][] {
	const tickets = list(work, 'tickets') as Level[];
	const all = (key: string) => tickets.flatMap((t) => list(t, key));
	const tasks = (list(work, 'tasks') as Level[]).filter((t) => list(t, 'proofs').length);
	const keptBranch = firstOf(all('kept_branches'), 'kept branch');
	const proof = firstOf(
		tasks.flatMap((t) => list(t, 'proofs')),
		'proof'
	);
	const asks = part(work, 'asks');
	const handover = part(work, 'handover');
	return [
		['Work', work],
		['ticket', firstOf(tickets, 'ticket')],
		['branch', firstOf(all('branches'), 'branch')],
		['kept branch', keptBranch],
		['stage', firstOf(list(keptBranch, 'stages'), 'stage')],
		['commit', firstOf(all('commits'), 'commit')],
		['session', firstOf(list(work, 'sessions'), 'session')],
		['credit', firstOf(list(work, 'repo_credits'), 'credit')],
		['dropped ticket', firstOf(list(work, 'dropped'), 'dropped ticket')],
		['task', firstOf(tasks, 'task')],
		['proof', proof],
		['asks', asks],
		['ask line', firstOf(list(asks, 'lines'), 'ask line')],
		['handover', handover],
		['newer plan', part(handover, 'newer')],
		['rule', firstOf(list(handover, 'rules'), 'rule')],
		['assumption', firstOf(list(work, 'assumptions'), 'assumption')],
		['step', firstOf(list(work, 'steps'), 'step')]
	];
}

describe('the served Work and the API types', () => {
	it('the served Work and the typed fixture have the same keys at every level', () => {
		const served = levels(firstOf(response.works, 'served Work'));
		const typed = new Map(levels(KEPT as unknown as Level));
		const differences: string[] = [];
		for (const [level, entry] of served) {
			const servedKeys = new Set(Object.keys(entry));
			const typedKeys = new Set(Object.keys(typed.get(level) ?? {}));
			for (const key of servedKeys) {
				if (!typedKeys.has(key))
					differences.push(`${level}: the API serves "${key}", the type lacks it`);
			}
			for (const key of typedKeys) {
				if (!servedKeys.has(key))
					differences.push(`${level}: the type has "${key}", the API does not serve it`);
			}
		}
		expect(differences).toEqual([]);
	});
});
