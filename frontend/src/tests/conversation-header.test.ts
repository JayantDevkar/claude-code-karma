import { describe, it, expect, afterEach, vi } from 'vitest';
import { render, cleanup, fireEvent } from '@testing-library/svelte';
import type { ConversationEntity, LiveSessionSummary } from '$lib/api-types';
import ConversationHeader from '$lib/components/conversation/ConversationHeader.svelte';
import { stateWords } from '$lib/components/timeline/conversation-turns';

afterEach(cleanup);

const entity = {
	uuid: 'abcdef12-0000-0000-0000-000000000000',
	slug: 'ferry',
	session_titles: ['Fix the seat that was sold twice'],
	models_used: [],
	git_branches: ['fix/seat-holds'],
	start_time: '2026-12-29T09:00:00Z',
	end_time: '2026-12-29T10:00:00Z',
	duration_seconds: 3600
} as unknown as ConversationEntity;

const live = (status: string) =>
	({ status, session_id: 'abc', can_focus_terminal: true }) as unknown as LiveSessionSummary;

const page = (liveStatus: LiveSessionSummary | null, onShowWaiting = vi.fn()) =>
	render(ConversationHeader, {
		props: {
			entity,
			encodedName: '-x-ferry',
			sessionSlug: 'ferry',
			projectPath: '/x/ferry',
			liveStatus,
			onShowWaiting
		}
	});

describe('the slim header', () => {
	it('keeps the breadcrumbs, branch, sync state and copy id', () => {
		const view = page(null);
		expect(view.getByRole('heading', { level: 1 }).textContent).toContain('seat');
		for (const name of ['Dashboard', 'Projects', 'ferry']) {
			expect(view.getByRole('link', { name })).toBeTruthy();
		}
		expect(view.container.textContent).toContain('fix/seat-holds');
		expect(view.container.textContent).toContain('Synced');
		expect(view.getByRole('button', { name: 'Copy session ID' })).toBeTruthy();
		// Without a live record nothing is said about what waits
		expect(view.container.textContent).toContain('Last activity');
		expect(view.container.textContent).not.toContain('Nothing waits');
	});

	it('makes the waiting state a button that goes there', async () => {
		const go = vi.fn();
		const view = page(live('waiting'), go);
		await fireEvent.click(view.getByRole('button', { name: 'Waiting on you' }));
		expect(go).toHaveBeenCalledOnce();
		expect(view.getByRole('button', { name: /terminal window/ })).toBeTruthy();
	});

	it('words each state', () => {
		expect(stateWords('active', null)).toBe('Working');
		expect(stateWords(null, null)).toBe('');
		expect(stateWords('ended', '2026-12-01T10:00:00Z')).toMatch(/^Finished .*Dec 1/);
	});

	it('says Running for a subagent that is running', () => {
		const agent = {
			is_subagent: true,
			agent_id: 'a1',
			git_branches: [],
			models_used: [],
			tools_used: {},
			end_time: new Date().toISOString()
		} as unknown as ConversationEntity;
		const view = render(ConversationHeader, {
			props: {
				entity: agent,
				encodedName: '-x-ferry',
				sessionSlug: 'ferry',
				liveStatus: {
					status: 'active',
					subagents: { a1: { status: 'running' } }
				} as unknown as LiveSessionSummary
			}
		});
		expect(view.getByText('Running')).toBeTruthy();
	});

	// jsdom lays nothing out: what holds the height is checked, not the height
	it('holds the room of the waiting button and of Resume while the session works', async () => {
		const view = page(live('active'));
		const slot = () => view.container.querySelector('[data-state-slot]')!.className;
		const resume = () =>
			view.container.querySelector('[aria-label="Resume this session in a terminal"]')!
				.parentElement!;
		const working = slot();
		expect(working).toContain('min-h-7');
		expect(working).toContain('max-md:min-h-11');
		expect(resume().className).toContain('invisible');
		await view.rerender({ liveStatus: live('waiting') });
		expect(slot()).toBe(working);
		expect(resume().className).not.toContain('invisible');
	});
});
