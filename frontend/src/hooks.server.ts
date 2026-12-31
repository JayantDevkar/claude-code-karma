import { env } from '$env/dynamic/private';
import type { Handle } from '@sveltejs/kit';

const LOOPBACK_NAMES = ['localhost', '127.0.0.1', '[::1]'];
const HOST_PATTERN = /^(\[[0-9a-f:.]+\]|[a-z0-9._-]+)(:\d+)?$/i;

let reported: string | null = null;

function extraNames(): string[] {
	const value = env.CLAUDE_KARMA_ALLOWED_HOSTS || '[]';
	try {
		const names: unknown = JSON.parse(value);
		if (Array.isArray(names)) {
			return names
				.filter((name) => typeof name === 'string')
				.map((name) => name.toLowerCase());
		}
	} catch {
		// Not JSON: reported below
	}
	// Once per value, not on every request
	if (value !== reported) {
		reported = value;
		console.error(
			`CLAUDE_KARMA_ALLOWED_HOSTS is ignored, because it is not a JSON array: ${value}. Write it as '["karma.lan"]'.`
		);
	}
	return [];
}

/** Why this Host is refused, or null. The API applies the same rule (api/request_guard.py). */
function hostProblem(host: string | null): string | null {
	const name = HOST_PATTERN.exec(host ?? '')?.[1].toLowerCase();
	if (!name) return 'Host not allowed: the request needs exactly one valid Host header.';
	if (LOOPBACK_NAMES.includes(name) || extraNames().includes(name)) return null;
	return `Host not allowed: ${name}. If this is your Karma, set CLAUDE_KARMA_ALLOWED_HOSTS='${JSON.stringify([name])}'.`;
}

export const handle: Handle = async ({ event, resolve }) => {
	const problem = hostProblem(event.request.headers.get('host'));
	const response = problem ? new Response(problem, { status: 403 }) : await resolve(event);
	// A foreign page that frames the dashboard could steal clicks on it
	response.headers.set('X-Frame-Options', 'DENY');
	response.headers.set('Content-Security-Policy', "frame-ancestors 'none'");
	return response;
};
