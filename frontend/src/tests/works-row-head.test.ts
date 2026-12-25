import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render } from '@testing-library/svelte';
import type { Work } from '$lib/api-types';
import WorkRowHead from '$lib/components/works/WorkRowHead.svelte';
import { IDS, ONE_REPO, UNNAMED_LEAD } from './fixtures/works-chain';
import { WORK, unrecorded } from './fixtures/works-command-center';

afterEach(cleanup);

const NOW = Date.parse('2026-12-01T13:00:00Z');

const head = (work: Work, seen = '') =>
	render(WorkRowHead, { props: { work, joined: true, now: NOW, seen } });

describe('WorkRowHead', () => {
	it('links the key and title, and only those, to the Work page', () => {
		const { container, getByRole } = head(WORK);
		const link = getByRole('link', { name: 'ENG-100 Nightly export for large accounts' });
		expect(link.getAttribute('href')).toBe('/works/ENG-100');
		expect(link.getAttribute('data-work')).toBe('ENG-100');
		expect(container.querySelectorAll('a')).toHaveLength(1);
	});

	it('names a Work with no title by its key', () => {
		const { getByRole } = head({ ...WORK, title: '' });
		expect(getByRole('link', { name: 'ENG-100' })).toBeTruthy();
	});

	it('shows the chip, with the count of what needs you beside it', () => {
		const { getByText, container } = head(WORK);
		expect(getByText('2 need you')).toBeTruthy();
		const count = container.querySelector('[data-needs-count]')!;
		expect(count.textContent).toBe('2');
		expect(count.getAttribute('aria-hidden')).toBe('true');
	});

	it('has no count when nothing needs you', () => {
		const { container } = head(ONE_REPO);
		expect(container.querySelector('[data-needs-count]')).toBeNull();
	});

	it('says Lead busy for a Work whose lead is busy and that has no agents', () => {
		expect(ONE_REPO.peers).toEqual([]);
		const { getByText, container } = head(ONE_REPO);
		expect(getByText('Lead busy')).toBeTruthy();
		expect(container.querySelector('[data-tone="working"]')?.textContent).toBe('Lead busy');
	});

	it('shows the lead and its state as recorded', () => {
		const { getByText } = head(WORK);
		expect(getByText('export-lead · idle')).toBeTruthy();
	});

	it('shows the lead alone when its state is not recorded or empty', () => {
		const none = head({ ...WORK, lead_state: null });
		expect(none.getByText('export-lead')).toBeTruthy();
		expect(none.queryByText(/·/)).toBeNull();
		cleanup();
		const empty = head({ ...WORK, lead_state: '' });
		expect(empty.getByText('export-lead')).toBeTruthy();
		expect(empty.queryByText(/·/)).toBeNull();
	});

	it('shows no lead line for a Work with no lead', () => {
		const { queryByText } = head({ ...WORK, lead: '', lead_session: '' });
		expect(queryByText(/idle/)).toBeNull();
	});

	it("names a lead the record leaves unnamed by its leading session's id, with its state", () => {
		const id8 = IDS.schedNight.slice(0, 8);
		const { getByText } = head(UNNAMED_LEAD);
		expect(getByText(`${id8} · busy`)).toBeTruthy();
		cleanup();
		const named = head({
			...UNNAMED_LEAD,
			sessions: ONE_REPO.sessions,
			lead_session: ''
		});
		expect(named.getByText('sched-night · busy')).toBeTruthy();
	});

	it('reads a closed Work as Closed, with its lead but no lead state', () => {
		const { getByText, queryByText } = head({ ...WORK, closed: '2026-12-01' });
		expect(getByText('Closed')).toBeTruthy();
		expect(getByText('export-lead')).toBeTruthy();
		expect(queryByText(/idle/)).toBeNull();
	});

	it('clamps the brief\'s "after" line to two lines and keeps the whole line in its title', () => {
		const after = WORK.brief!.after;
		const { getByText } = head(WORK);
		const line = getByText(after);
		expect(line.classList).toContain('line-clamp-2');
		expect(line.getAttribute('title')).toBe(after);
	});

	it('says nothing about a brief that is not recorded, or when it was recorded', () => {
		const recorded = head(WORK);
		expect(recorded.queryByText(/Brief recorded/)).toBeNull();
		cleanup();
		const none = head(unrecorded());
		expect(none.queryByText(/brief/i)).toBeNull();
	});

	it('shows no repo strip and no PR count line', () => {
		const { container, queryByText } = head(WORK);
		expect(container.querySelector('[data-repo-strip]')).toBeNull();
		expect(container.querySelector('[data-repo-dot]')).toBeNull();
		expect(queryByText(/PRs/)).toBeNull();
	});
});
