/** Model families with a colour of their own; any other family still gets a name. */
export type ModelColor = 'opus' | 'sonnet' | 'haiku' | 'fable' | 'default';

const CURRENT = /claude-([a-z]+)-(\d{1,2})(?!\d)(?:[-.](\d{1,2})(?!\d))?/i;
const LEGACY = /claude-(\d{1,2})(?:[-.](\d{1,2}))?-([a-z]+)/i;
const ALIAS = /^(opus|sonnet|haiku|fable)\b/i;

const capital = (word: string) => word[0].toUpperCase() + word.slice(1).toLowerCase();

/** A model id as people say it: family and version ("Opus 5.5"). Reads the id, so new models need no edit here. */
export function getModelDisplayName(modelId: string): string {
	const id = modelId.trim();
	const current = CURRENT.exec(id);
	if (current)
		return `${capital(current[1])} ${[current[2], current[3]].filter(Boolean).join('.')}`;
	const legacy = LEGACY.exec(id);
	if (legacy) return `${capital(legacy[3])} ${[legacy[1], legacy[2]].filter(Boolean).join('.')}`;
	const alias = ALIAS.exec(id);
	if (alias) return capital(alias[1]);
	return id.replace(/^claude-/, '').replace(/-/g, ' ');
}

/** The colour family of the first (most used) model */
export function getModelColor(models: string[]): ModelColor {
	const primary = models?.[0]?.toLowerCase() ?? '';
	const families = ['opus', 'sonnet', 'haiku', 'fable'] as const;
	return families.find((family) => primary.includes(family)) ?? 'default';
}

/** The models a subagent ran on; before its first reply, the one it was asked to use */
export function agentModels(agent: {
	models_used?: string[] | null;
	model?: string | null;
}): string[] {
	if (agent.models_used?.length) return agent.models_used;
	const asked = agent.model?.trim();
	return asked && asked.toLowerCase() !== 'inherit' ? [asked] : [];
}

/** How many agents ran mainly on each model, most first */
export function countModels(
	agents: Parameters<typeof agentModels>[0][]
): { model: string; count: number }[] {
	const counts = new Map<string, { model: string; count: number }>();
	for (const agent of agents) {
		const [model] = agentModels(agent);
		if (!model) continue;
		const name = getModelDisplayName(model);
		const entry = counts.get(name) ?? { model, count: 0 };
		entry.count += 1;
		counts.set(name, entry);
	}
	return [...counts.values()].toSorted((a, b) => b.count - a.count);
}
