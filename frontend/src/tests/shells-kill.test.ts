import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { API_BASE } from '$lib/config';

const { invalidateAll } = vi.hoisted(() => ({ invalidateAll: vi.fn(async () => {}) }));
vi.mock('$app/navigation', () => ({ invalidateAll, goto: vi.fn() }));

import ShellsPage from '../routes/shells/+page.svelte';

const shell = {
	tool_use_id: 'toolu/1',
	shell_id: 'shell-1',
	session_uuid: 'aaaaaaaa-0000-0000-0000-000000000000',
	tool_name: 'Bash',
	command: 'sleep 100',
	description: null,
	spawned_at: '2026-01-01T00:00:00Z',
	terminated_at: null,
	terminated_by: null,
	exit_code: null,
	poll_count: 0,
	total_output_bytes: 0,
	polls: []
};

async function kill(answer: () => Promise<Response>) {
	const fetchMock = vi.fn((_url: string, _init?: RequestInit) => answer());
	vi.stubGlobal('fetch', fetchMock);
	const data = { shells: [shell], count: 1, rollup: [], filters: {} };
	render(ShellsPage, { props: { data } as never });
	await fireEvent.click(screen.getByRole('button', { name: 'Kill shell: sleep 100' }));
	await fireEvent.click(screen.getByRole('button', { name: 'Confirm killing shell sleep 100' }));
	return fetchMock;
}

describe('killing a shell', () => {
	afterEach(() => {
		cleanup();
		vi.unstubAllGlobals();
		vi.clearAllMocks();
	});

	it('posts to the API itself and shows no error when it works', async () => {
		const fetchMock = await kill(async () => new Response('{}', { status: 200 }));
		expect(fetchMock).toHaveBeenCalledExactlyOnceWith(`${API_BASE}/shells/toolu%2F1/kill`, {
			method: 'POST'
		});
		await waitFor(() => expect(invalidateAll).toHaveBeenCalled());
		expect(screen.queryByRole('alert')).toBeNull();
	});

	it('shows why the API refused', async () => {
		const body = JSON.stringify({ detail: 'Origin not allowed: http://evil.example.' });
		await kill(async () => new Response(body, { status: 403 }));
		expect(await screen.findByRole('alert')).toHaveTextContent(
			'Could not kill the shell: Origin not allowed: http://evil.example.'
		);
	});

	it('says so when the API does not answer', async () => {
		await kill(async () => {
			throw new TypeError('Failed to fetch');
		});
		expect(await screen.findByRole('alert')).toHaveTextContent('the Karma API did not answer');
	});
});
