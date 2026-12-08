const STORAGE_KEY = 'karma:works:seen';

function readAll(): Record<string, unknown> {
	try {
		const parsed: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '{}');
		return parsed && typeof parsed === 'object' && !Array.isArray(parsed)
			? (parsed as Record<string, unknown>)
			: {};
	} catch {
		return {};
	}
}

/** When this Work was last looked at, or '' if never or if storage cannot be read */
export function readSeen(key: string): string {
	const iso = readAll()[key];
	return typeof iso === 'string' ? iso : '';
}

export function markSeen(key: string, iso: string): void {
	try {
		localStorage.setItem(STORAGE_KEY, JSON.stringify({ ...readAll(), [key]: iso }));
	} catch {
		// Storage can be full or blocked; the next visit then starts from nothing
	}
}
