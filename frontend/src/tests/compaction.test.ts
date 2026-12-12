import { describe, expect, it } from 'vitest';
import { compactionOverview } from '$lib/utils/compaction';

const at = (n: number) => `2026-12-06T10:0${n}:00Z`;

describe('compactionOverview', () => {
	it('folds four auto compactions into one line of sizes', () => {
		const view = compactionOverview(
			[362_000, 565_000, 459_000, 833_000].map((pre_tokens, i) => ({
				summary: 'Conversation compacted',
				trigger: 'auto' as const,
				pre_tokens,
				timestamp: at(i)
			})),
			4
		);
		expect(view).toEqual({
			count: 4,
			triggers: 'auto',
			points: [
				{ label: '362.0K', at: at(0) },
				{ label: '565.0K', at: at(1) },
				{ label: '459.0K', at: at(2) },
				{ label: '833.0K', at: at(3) }
			],
			summaries: []
		});
	});

	it('counts mixed triggers and keeps a real summary', () => {
		const view = compactionOverview([
			{ summary: 'Conversation compacted', trigger: 'auto', pre_tokens: 200_000 },
			{ summary: 'Moved the export to a queue', trigger: 'manual' }
		]);
		expect(view.triggers).toBe('1 auto, 1 manual');
		expect(view.points).toEqual([{ label: '200.0K', at: null }]);
		expect(view.summaries).toEqual(['Moved the export to a queue']);
	});

	it('still says it compacted when the details are missing', () => {
		expect(compactionOverview([], 2)).toEqual({
			count: 2,
			triggers: '',
			points: [],
			summaries: []
		});
		expect(compactionOverview(['Old summary text']).summaries).toEqual(['Old summary text']);
	});
});
