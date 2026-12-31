// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from 'vitest';

const { env } = vi.hoisted(() => ({ env: {} as Record<string, string | undefined> }));
vi.mock('$env/dynamic/private', () => ({ env }));

import { handle } from '../hooks.server';

async function request(host?: string) {
	const resolve = vi.fn(async () => new Response('private page'));
	const event = {
		request: new Request('http://localhost:5180/', {
			headers: host === undefined ? {} : { host }
		})
	};
	const response = await handle({ event, resolve } as unknown as Parameters<typeof handle>[0]);
	return { status: response.status, body: await response.text(), response, resolve };
}

describe('the dashboard server', () => {
	beforeEach(() => {
		delete env.CLAUDE_KARMA_ALLOWED_HOSTS;
	});

	it.each(['localhost', 'localhost:5180', 'LOCALHOST:5180', '127.0.0.1:5180', '[::1]:5180'])(
		'serves %s',
		async (host) => {
			expect(await request(host)).toMatchObject({ status: 200, body: 'private page' });
		}
	);

	it.each(['evil.example', 'evil.example:5180', 'localhost.evil.example', '0.0.0.0:5180'])(
		'refuses %s and names the setting that allows it',
		async (host) => {
			const { status, body, resolve } = await request(host);
			const name = host.replace(/:5180$/, '');
			expect(status).toBe(403);
			expect(body).toContain(`Host not allowed: ${name}.`);
			expect(body).toContain(`CLAUDE_KARMA_ALLOWED_HOSTS='["${name}"]'`);
			expect(resolve).not.toHaveBeenCalled();
		}
	);

	it.each([
		undefined,
		'',
		'localhost:',
		'localhost, evil.example',
		'evil.example@localhost',
		'localhost@evil.example',
		'[::1]evil.example',
		'::1'
	])('refuses a missing or malformed Host: %s', async (host) => {
		const { status, body, resolve } = await request(host);
		expect(status).toBe(403);
		expect(body).toContain('Host not allowed');
		expect(resolve).not.toHaveBeenCalled();
	});

	it('adds the extra names to the loopback ones', async () => {
		env.CLAUDE_KARMA_ALLOWED_HOSTS = '["Karma.lan"]';
		expect((await request('karma.lan:5180')).status).toBe(200);
		expect((await request('KARMA.LAN')).status).toBe(200);
		expect((await request('localhost:5180')).status).toBe(200);
		expect((await request('evil.example')).status).toBe(403);
	});

	it.each(['karma.lan', '"karma.lan"', '{"karma.lan": 1}', '[null, 1]', ''])(
		'takes no extra names from %s',
		async (value) => {
			env.CLAUDE_KARMA_ALLOWED_HOSTS = value;
			expect((await request('karma.lan')).status).toBe(403);
			expect((await request('localhost')).status).toBe(200);
		}
	);

	it.each(['localhost', 'evil.example'])('forbids framing in its answer to %s', async (host) => {
		const { response } = await request(host);
		expect(response.headers.get('X-Frame-Options')).toBe('DENY');
		expect(response.headers.get('Content-Security-Policy')).toBe("frame-ancestors 'none'");
	});
});
