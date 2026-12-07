import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, cleanup } from '@testing-library/svelte';
import type { Writable } from 'svelte/store';
import type { WorksResponse } from '$lib/api-types';
import { WORK } from './fixtures/works-command-center';
import Harness from './fixtures/RepoPageHarness.svelte';
import TicketHarness from './fixtures/TicketPageHarness.svelte';

vi.mock('$app/stores', async () => {
	const { writable } = await import('svelte/store');
	return { page: writable({ url: new URL('http://localhost/works'), params: {} }) };
});

const { page } = await import('$app/stores');

const NOW = Date.parse('2026-12-01T13:00:00Z');

const answer = (source: WorksResponse['source'] = 'local-agent'): WorksResponse => ({
	works: [WORK],
	source,
	detail: null,
	fetched_at: '2026-12-01T12:57:00Z'
});

function at(key: string, repo: string) {
	(page as unknown as Writable<unknown>).set({
		url: new URL(`http://localhost/works/${key}/${repo}`),
		params: { key, repo }
	});
}

afterEach(cleanup);

describe('works repo page', () => {
	it("draws the repo's part of the Work it names", () => {
		at('ENG-100', 'infra');
		const { getByText } = render(Harness, {
			props: { res: answer(), status: 'ready', now: NOW }
		});
		expect(getByText('Provides the bucket and the job')).toBeTruthy();
	});

	it('passes on whether local-agent joined the record', () => {
		at('ENG-100', 'infra');
		const { container } = render(Harness, {
			props: { res: answer('records'), status: 'ready', now: NOW }
		});
		expect(container.textContent).not.toMatch(/No branch yet/);
		expect(container.textContent).toMatch(/Branches not read/);
	});

	it('draws nothing for a Work that is not there, or before the answer arrives', () => {
		at('ENG-999', 'infra');
		const missing = render(Harness, { props: { res: answer(), status: 'ready', now: NOW } });
		expect(missing.container.textContent?.trim()).toBe('');
		cleanup();
		at('ENG-100', 'infra');
		const loading = render(Harness, { props: { res: null, status: 'loading', now: NOW } });
		expect(loading.container.textContent?.trim()).toBe('');
	});
});

describe('works ticket page', () => {
	function atTicket(key: string, repo: string, ticket: string) {
		(page as unknown as Writable<unknown>).set({
			url: new URL(`http://localhost/works/${key}/${repo}/${ticket}`),
			params: { key, repo, ticket }
		});
	}

	it('draws the ticket the address names, and passes on whether local-agent joined', () => {
		atTicket('ENG-100', 'infra', 'ENG-104');
		const { getByText, container } = render(TicketHarness, {
			props: { res: answer(), status: 'ready', now: NOW }
		});
		expect(getByText('Infra: export bucket and job role')).toBeTruthy();
		expect(container.textContent).toMatch(/PR #230 open/);
		cleanup();
		atTicket('ENG-100', 'infra', 'ENG-105');
		const records = render(TicketHarness, {
			props: { res: answer('records'), status: 'ready', now: NOW }
		});
		expect(records.container.textContent).toMatch(/Branches not read/);
	});

	it('draws nothing for a Work that is not there, or before the answer arrives', () => {
		atTicket('ENG-999', 'infra', 'ENG-104');
		const missing = render(TicketHarness, {
			props: { res: answer(), status: 'ready', now: NOW }
		});
		expect(missing.container.textContent?.trim()).toBe('');
		cleanup();
		atTicket('ENG-100', 'infra', 'ENG-104');
		const loading = render(TicketHarness, {
			props: { res: null, status: 'loading', now: NOW }
		});
		expect(loading.container.textContent?.trim()).toBe('');
	});
});
