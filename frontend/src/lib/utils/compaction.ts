import type { CompactionSummary } from '$lib/api-types';
import { formatTokens } from '$lib/utils';

// The boundary marker's own text, not a summary of anything
const BOILERPLATE = /^conversation compacted\.?$/i;

export interface CompactionOverview {
	count: number;
	/** "auto", "manual", "3 auto, 1 manual", or empty when unknown */
	triggers: string;
	/** The context size at each compaction, with the time that finds it in the conversation */
	points: { label: string; at: string | null }[];
	/** Summary text worth reading; the boilerplate marker is left out */
	summaries: string[];
}

export function compactionOverview(
	entries: (CompactionSummary | string)[],
	count?: number
): CompactionOverview {
	const objects = entries.filter((e): e is CompactionSummary => typeof e === 'object' && !!e);
	const auto = objects.filter((e) => e.trigger === 'auto').length;
	const manual = objects.filter((e) => e.trigger === 'manual').length;
	const triggers =
		auto && manual ? `${auto} auto, ${manual} manual` : auto ? 'auto' : manual ? 'manual' : '';
	return {
		count: Math.max(count ?? 0, entries.length, 1),
		triggers,
		points: objects
			.filter((e) => (e.pre_tokens ?? 0) > 0)
			.map((e) => ({ label: formatTokens(e.pre_tokens), at: e.timestamp ?? null })),
		summaries: entries
			.map((e) => (typeof e === 'string' ? e : e.summary).trim())
			.filter((s) => s && !BOILERPLATE.test(s))
	};
}
