/** How a tool result reads best: plain text, pretty-printed JSON, or the fields of a JSON object */
export type ResultView =
	| { kind: 'text'; text: string }
	| { kind: 'json'; text: string; trailing: string }
	| { kind: 'fields'; fields: ResultField[]; trailing: string };

export interface ResultField {
	key: string;
	value: string;
	/** A value with line breaks, shown as a block rather than inline */
	block: boolean;
	/** Nested JSON, shown in a fixed-width font */
	code: boolean;
}

const MAX_FIELDS = 40;
// Bash results often end with a line Claude Code adds, such as "Shell cwd was reset to …"
const MAX_TRAILING_LINES = 3;

function parseLeadingJson(raw: string): { value: unknown; trailing: string } | null {
	const trimmed = raw.trim();
	if (!/^[[{]/.test(trimmed)) return null;
	let end = trimmed.length;
	for (let i = 0; i <= MAX_TRAILING_LINES && end > 0; i++) {
		try {
			const value = JSON.parse(trimmed.slice(0, end));
			const trailing = trimmed.slice(end).trim();
			// JSON Lines read better as the text they are
			return /^[[{]/.test(trailing) ? null : { value, trailing };
		} catch {
			end = trimmed.lastIndexOf('\n', end - 1);
		}
	}
	return null;
}

function field(key: string, v: unknown): ResultField {
	if (v === null || typeof v !== 'object') {
		const value = v === null ? 'null' : String(v);
		return { key, value, block: typeof v === 'string' && v.includes('\n'), code: false };
	}
	const value = JSON.stringify(v, null, 2);
	return { key, value, block: value.includes('\n'), code: true };
}

export function resultView(raw: string): ResultView {
	const parsed = parseLeadingJson(raw);
	if (!parsed) return { kind: 'text', text: raw };
	const { value, trailing } = parsed;
	if (value && typeof value === 'object' && !Array.isArray(value)) {
		const entries = Object.entries(value);
		if (entries.length > 0 && entries.length <= MAX_FIELDS) {
			return { kind: 'fields', fields: entries.map(([k, v]) => field(k, v)), trailing };
		}
	}
	return { kind: 'json', text: JSON.stringify(value, null, 2), trailing };
}

/** "820 characters", "12 KB", "1.4 MB" for a result's length in characters */
export function resultSize(chars: number): string {
	if (chars < 1024) return `${chars} characters`;
	if (chars < 1024 * 1024) return `${Math.round(chars / 1024)} KB`;
	return `${(chars / 1024 / 1024).toFixed(1)} MB`;
}

/** Full tool results already fetched, by "<session uuid>/<tool id>"; a result never changes once written */
const MAX_ENTRIES = 50;
const entries = new Map<string, string>();

export const fullResultCache = {
	get(key: string): string | undefined {
		return entries.get(key);
	},
	set(key: string, value: string): void {
		entries.delete(key);
		entries.set(key, value);
		if (entries.size > MAX_ENTRIES) entries.delete(entries.keys().next().value as string);
	}
};
