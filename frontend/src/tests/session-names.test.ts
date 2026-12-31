import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, cleanup, fireEvent, waitFor } from '@testing-library/svelte';
import type {
	LiveSessionSummary,
	SessionDetail,
	SessionWithContext,
	SubagentSessionDetail
} from '$lib/api-types';
import { getSessionPathSegment, getSessionUrlIdentifier } from '$lib/utils/sessionIdentifier';
import { installMemoryStorage } from './fixtures/memory-storage';

const goto = vi.hoisted(() => vi.fn());
vi.mock('$app/navigation', () => ({ goto }));
vi.mock('$app/environment', () => ({ browser: true }));

const { default: SessionCard } = await import('$lib/components/SessionCard.svelte');
const { default: GlobalSessionCard } = await import('$lib/components/GlobalSessionCard.svelte');
const { default: LiveSessionsTerminal } =
	await import('$lib/components/LiveSessionsTerminal.svelte');
const { default: LiveSessionsSection } = await import('$lib/components/LiveSessionsSection.svelte');
const { default: HomeSessionsStrip } =
	await import('$lib/components/home/HomeSessionsStrip.svelte');
const { default: ConversationHeader } =
	await import('$lib/components/conversation/ConversationHeader.svelte');
const { default: ConversationOverview } =
	await import('$lib/components/conversation/ConversationOverview.svelte');
const { default: CommandPalette } =
	await import('$lib/components/command-palette/CommandPalette.svelte');
const { commandPalette } = await import('$lib/stores/commandPalette');

const ID_A = '0b6f2c1e-5d4a-4c8e-9f3b-7a1d2e3f4a5b';
const ID_B = '7c1d9e2f-1a2b-4c3d-8e4f-5a6b7c8d9e0f';
const NAME = 'billing / fix';
const PROJECT = '-Users-me-repo';

const session = (over: Partial<SessionWithContext> = {}): SessionWithContext => ({
	uuid: ID_A,
	slug: 'calm-fox',
	message_count: 3,
	start_time: '2026-01-10T10:00:00Z',
	models_used: [],
	subagent_count: 0,
	has_todos: false,
	git_branches: [],
	project_path: '/Users/me/repo',
	project_name: 'repo',
	project_encoded_name: PROJECT,
	...over
});

const live = (over: Partial<LiveSessionSummary> = {}) =>
	({
		session_id: ID_A,
		state: 'LIVE',
		status: 'active',
		cwd: '/Users/me/repo',
		project_encoded_name: PROJECT,
		started_at: '2026-01-10T10:00:00Z',
		updated_at: '2026-01-10T10:05:00Z',
		duration_seconds: 300,
		idle_seconds: 0,
		message_count: 3,
		subagent_count: 0,
		slug: 'calm-fox',
		session_name: null,
		transcript_exists: true,
		subagents: {},
		active_subagent_count: 0,
		total_subagent_count: 0,
		...over
	}) as LiveSessionSummary;

function serve(routes: Record<string, unknown>) {
	vi.stubGlobal(
		'fetch',
		vi.fn(async (url: string) => {
			const hit = Object.keys(routes).find((path) => String(url).includes(path));
			return { ok: !!hit, status: hit ? 200 : 404, json: async () => routes[hit ?? ''] };
		})
	);
}

// jsdom has no scrollIntoView; bits-ui calls it when the palette selection moves
Element.prototype.scrollIntoView ??= () => {};

beforeEach(() => {
	installMemoryStorage();
	serve({});
});

afterEach(() => {
	commandPalette.close();
	cleanup();
	goto.mockReset();
	vi.unstubAllGlobals();
});

describe('URL identifiers', () => {
	it('never use the name', () => {
		expect(getSessionUrlIdentifier(session({ session_name: NAME }))).toBe('calm-fox');
		expect(getSessionUrlIdentifier(session({ session_name: NAME, slug: '' }))).toBe(
			ID_A.slice(0, 12)
		);
		// toSessionWithContext turns a missing slug into ''
		expect(getSessionPathSegment(ID_A, '', '')).toBe(ID_A.slice(0, 12));
	});
});

describe.each([
	['SessionCard', SessionCard, { projectEncodedName: PROJECT }],
	['GlobalSessionCard', GlobalSessionCard, {}]
])('%s', (_label, Card, extra) => {
	const card = (s: SessionWithContext, liveSession: LiveSessionSummary | null = null) => {
		const { container } = render(Card as any, { props: { session: s, liveSession, ...extra } });
		const link = container.querySelector('a[data-list-item]')!;
		return { label: link.getAttribute('aria-label')!, href: link.getAttribute('href') };
	};

	it('shows the name and links by slug', () => {
		const { label, href } = card(session({ session_name: NAME, session_titles: ['A title'] }));
		expect(label).toContain(`Session ${NAME},`);
		expect(href).toBe(`/projects/${PROJECT}/calm-fox`);
	});

	it('takes a fresh rename from its own live session', () => {
		const { label } = card(
			session({ session_name: 'old name' }),
			live({ session_name: 'new name' })
		);
		expect(label).toContain('Session new name,');
	});

	it('does not take the name of a sibling that shares its slug', () => {
		const sibling = live({ session_id: ID_B, session_name: 'sibling name' });
		expect(card(session({ session_name: 'own name' }), sibling).label).toContain('own name');
		cleanup();
		expect(card(session(), sibling).label).toContain('Session calm-fox,');
	});

	it('is announced by the prompt it shows when it has no name or title', () => {
		const { label } = card(session({ initial_prompt: 'Fix the export' }));
		expect(label).toContain('Session Fix the export,');
	});
});

describe('live lists', () => {
	it.each([
		['LiveSessionsTerminal', LiveSessionsTerminal, '.session-id'],
		['HomeSessionsStrip', HomeSessionsStrip, '.id']
	])('%s labels by name and links by slug or id', async (_label, List, selector) => {
		serve({
			'/live-sessions/active': [
				live({ session_name: NAME }),
				live({ session_id: ID_B, slug: null, session_name: NAME })
			]
		});
		const { container } = render(List);
		await waitFor(() => expect(container.querySelectorAll(selector)).toHaveLength(2));
		for (const label of container.querySelectorAll(selector)) {
			expect(label).toHaveTextContent(NAME);
		}
		const hrefs = [...container.querySelectorAll('a[href^="/projects/"]')].map((a) =>
			a.getAttribute('href')
		);
		expect(hrefs.sort()).toEqual([
			`/projects/${PROJECT}/${ID_B.slice(0, 12)}`,
			`/projects/${PROJECT}/calm-fox`
		]);
	});

	it('LiveSessionsSection finds a session by name and still by slug', async () => {
		serve({
			'/live-sessions/active': [
				live({ session_name: 'Billing fix' }),
				live({ session_id: ID_B, slug: 'loud-owl', session_name: 'Tax run' })
			]
		});
		const { container, rerender } = render(LiveSessionsSection, {
			props: { searchQuery: 'billing' }
		});
		const names = () =>
			[...container.querySelectorAll('.session-name')].map((n) => n.textContent);
		await waitFor(() => expect(names()).toEqual(['Billing fix']));
		await rerender({ searchQuery: 'loud-owl' });
		expect(names()).toEqual(['Tax run']);
	});
});

describe('ConversationHeader', () => {
	const header = (over: Partial<SessionDetail>) =>
		render(ConversationHeader, {
			props: {
				entity: session(over) as SessionDetail,
				encodedName: PROJECT,
				sessionSlug: 'calm-fox',
				projectPath: '/Users/me/repo'
			}
		});

	it('shows the name as title and last breadcrumb, and no slug beside it', () => {
		const { getByRole, getAllByText, getByLabelText, queryByText } = header({
			session_name: NAME
		});
		expect(getByRole('heading', { level: 1 })).toHaveTextContent(NAME);
		expect(getAllByText(NAME)).toHaveLength(2);
		expect(queryByText('calm-fox')).toBeNull();
		expect(getByLabelText('Copy session ID').title).toContain('Slug: calm-fox');
	});

	it('always shows the sync state: Syncing while live, Synced otherwise', async () => {
		const props = {
			entity: session() as SessionDetail,
			encodedName: PROJECT,
			sessionSlug: 'calm-fox'
		};
		const { getByText, rerender } = render(ConversationHeader, { props });
		const state = getByText('Synced');
		await rerender({ ...props, liveStatus: live() });
		expect(getByText('Syncing')).toBe(state);
		await rerender({ ...props, liveStatus: live({ message_count: 4 }) });
		expect(getByText('Syncing')).toBe(state);
		await rerender({ ...props, liveStatus: live({ status: 'ended' }) });
		expect(getByText('Synced')).toBe(state);
	});

	it('says Syncing on a subagent only while its parent lists it as running', async () => {
		const props = {
			entity: {
				...session(),
				agent_id: 'a1',
				is_subagent: true,
				context: 'subagent',
				parent_session_uuid: 'p1'
			} as unknown as SubagentSessionDetail,
			encodedName: PROJECT,
			sessionSlug: 'calm-fox'
		};
		const agents = (status: string) =>
			live({ subagents: { a1: { agent_id: 'a1', status } } } as never);
		const { getByText, rerender } = render(ConversationHeader, {
			props: { ...props, liveStatus: live() }
		});
		expect(getByText('Synced')).toBeTruthy();
		await rerender({ ...props, liveStatus: agents('running') });
		expect(getByText('Syncing')).toBeTruthy();
		await rerender({ ...props, liveStatus: agents('completed') });
		expect(getByText('Synced')).toBeTruthy();
	});

	it('names every model it ran on, most used first', () => {
		const { getByTitle } = header({ models_used: ['claude-fable-5-1', 'claude-opus-5-5'] });
		expect(getByTitle('Models, most used first: Fable 5.1, Opus 5.5')).toHaveTextContent(
			/Fable 5\.1\s*Opus 5\.5/
		);
	});

	it('shows a name with markup as plain text', () => {
		const { getByRole } = header({ session_name: '<b>bold</b>' });
		const heading = getByRole('heading', { level: 1 });
		expect(heading).toHaveTextContent('<b>bold</b>');
		expect(heading.querySelector('b')).toBeNull();
	});
});

describe('session page tab title', () => {
	it('uses the name', async () => {
		serve({
			'/sessions/lookup': { uuid: ID_A, slug: 'calm-fox', project_encoded_name: PROJECT },
			'/tools': [],
			'/tasks': [],
			'/tickets': [],
			[`/sessions/${ID_A}`]: { uuid: ID_A, session_titles: ['A title'], session_name: NAME }
		});
		const { load } =
			await import('../routes/projects/[project_id]/[session_slug]/+page.server');
		const data = await load({
			params: { project_id: PROJECT, session_slug: 'calm-fox' },
			fetch
		} as unknown as Parameters<typeof load>[0]);
		expect(data.title).toContain(NAME);
		expect(data.title).not.toContain('A title');
	});
});

describe('ConversationOverview titles', () => {
	const titles = (over: Partial<SessionDetail>) => {
		const { queryByRole } = render(ConversationOverview, {
			props: {
				entity: session(over) as SessionDetail,
				toolsArray: [],
				totalToolCalls: 0,
				projectEncoded: PROJECT
			}
		});
		const heading = queryByRole('heading', { name: /Titles? \(/ });
		const list = heading?.parentElement?.nextElementSibling;
		return {
			heading: heading?.textContent?.trim(),
			items: [...(list?.querySelectorAll('p') ?? [])].map((p) => p.textContent?.trim())
		};
	};

	it('lists every generated title when a name takes the header', () => {
		expect(titles({ session_name: NAME, session_titles: ['One', 'Two'] })).toEqual({
			heading: 'Generated Titles (2)',
			items: ['One', 'Two']
		});
		cleanup();
		expect(titles({ session_name: NAME, session_titles: ['One'] }).items).toEqual(['One']);
	});

	it('lists only the titles after the first when there is no name', () => {
		expect(titles({ session_titles: ['One', 'Two'] })).toEqual({
			heading: 'Additional Titles (1)',
			items: ['Two']
		});
		cleanup();
		expect(titles({ session_titles: ['One'] }).heading).toBeUndefined();
	});
});

describe('CommandPalette', () => {
	const open = async (sessions: Partial<SessionWithContext>[]) => {
		serve({ '/sessions/all': { sessions }, '/projects': [] });
		render(CommandPalette);
		commandPalette.open();
		await waitFor(() => expect(items().length).toBe(sessions.length));
	};
	const items = () =>
		[...document.querySelectorAll<HTMLElement>('.cmd-item')].filter((el) =>
			el.textContent?.includes('ago')
		);

	it('keeps two sessions with one name apart and links them by id', async () => {
		const slug = null as unknown as string;
		await open([
			session({ session_name: NAME, slug }),
			session({ uuid: ID_B, session_name: NAME, slug })
		]);
		const [a, b] = items();
		expect(a).toHaveTextContent(NAME);
		expect(b).toHaveTextContent(NAME);
		expect(a.getAttribute('data-value')).not.toBe(b.getAttribute('data-value'));

		await fireEvent.click(b);
		const href = `/projects/${PROJECT}/${ID_B.slice(0, 12)}`;
		expect(goto).toHaveBeenCalledWith(href);
		const recent = JSON.parse(localStorage.getItem('claude-code-karma-recent-searches')!);
		expect(recent[0]).toMatchObject({
			id: `session-${ID_B.slice(0, 12)}`,
			label: NAME,
			path: href
		});
	});

	it('still finds a named session by its generated title', async () => {
		await open([
			session({ session_name: NAME, session_titles: ['Quarterly export'] }),
			session({ uuid: ID_B, session_name: 'tax run', slug: 'loud-owl' })
		]);
		const input = document.querySelector<HTMLInputElement>('.cmd-input')!;
		await fireEvent.input(input, { target: { value: 'quarterly' } });
		await waitFor(() => expect(items()).toHaveLength(1));
		expect(items()[0]).toHaveTextContent(NAME);
	});
});
