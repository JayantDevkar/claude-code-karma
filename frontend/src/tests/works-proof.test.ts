import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render } from '@testing-library/svelte';
import type { TaskProof, Work, WorkTask } from '$lib/api-types';
import NeedsYou from '$lib/components/works/NeedsYou.svelte';
import TaskDigest from '$lib/components/works/TaskDigest.svelte';
import { needItems } from '$lib/utils/works-view';
import { KEPT } from './fixtures/works-chain';
import { unrecorded, WORK } from './fixtures/works-command-center';

afterEach(cleanup);

const NOW = Date.parse('2026-12-07T13:00:00Z');
const AT = '2026-12-06T12:00:00Z';
const EXPORTER = '33333333-3333-4333-8333-333333333333';

/** The date a time reads as, worked out from local time so no test depends on the machine's zone */
const day = (iso: string) => `Dec ${new Date(iso).getDate()}`;

const proof = (over: Partial<TaskProof> = {}): TaskProof => ({
	names: 'a1a1a1a',
	branch: 'dev',
	at: AT,
	who: 'eng-100-exporter',
	way: 'output',
	session: EXPORTER,
	raw_way: '',
	...over
});

/** A kept Work that lists the exporter session with no name */
const UNNAMED: Work = {
	...WORK,
	read: 'kept',
	sessions: [{ ...KEPT.sessions[2], id: EXPORTER, name: '' }]
};

/** A hand-back whose reply does not say "done" */
const handBack = (over: Partial<WorkTask> = {}): WorkTask => ({
	...WORK.tasks[0],
	title: 'Copy the commits to dev',
	outcome: '',
	extra: [],
	open: [],
	committed: '',
	ready_for_you: 'Copy a1a1a1a and b2b2b2b to dev.',
	proofs: [],
	...over
});

const digest = (task: WorkTask, work: Work = WORK) =>
	render(TaskDigest, { props: { task, work, now: NOW } });

const needs = (task: WorkTask, expanded = false, work: Work = unrecorded()) =>
	render(NeedsYou, {
		props: {
			items: needItems({ ...work, tasks: [task] }),
			scopeLabel: 'all Works',
			now: NOW,
			expanded
		}
	});

const lines = (container: HTMLElement) => [...container.querySelectorAll('p[data-proof]')];

describe('TaskDigest proof lines', () => {
	it('one proof reads "commit a1a1a1a is on dev" with who, how known and the date', () => {
		const { container } = digest(handBack({ proofs: [proof()] }));
		expect(lines(container).map((p) => p.textContent)).toEqual([
			`commit a1a1a1a is on dev · eng-100-exporter · ${day(AT)}`
		]);
		cleanup();
		const timing = digest(handBack({ proofs: [proof({ way: 'timing' })] }));
		expect(lines(timing.container)[0].textContent).toBe(
			`commit a1a1a1a is on dev · eng-100-exporter · by timing · ${day(AT)}`
		);
		cleanup();
		const none = digest(handBack({ proofs: [proof({ way: 'none', who: '' })] }));
		expect(lines(none.container)[0].textContent).toBe(
			`commit a1a1a1a is on dev · no session found · ${day(AT)}`
		);
	});

	it("a proof credited to a listed session with no name reads that session's id, as its commit does", () => {
		const task = handBack({ proofs: [proof({ who: '' })] });
		const { container } = digest(task, UNNAMED);
		const line = `commit a1a1a1a is on dev · 33333333 · ${day(AT)}`;
		expect(lines(container)[0].textContent).toBe(line);
		cleanup();
		const listed = needs(task, false, {
			...unrecorded(),
			read: 'kept',
			sessions: UNNAMED.sessions
		});
		expect(lines(listed.container)[0].textContent).toBe(line);
	});

	it('plain text: no link or other element inside the line', () => {
		const { container } = digest(handBack({ proofs: [proof()] }));
		const [line] = lines(container);
		expect(line.children).toHaveLength(0);
		expect(container.querySelector('p[data-proof] a')).toBeNull();
	});

	it("the id shown is the one the hand-back wrote, not the copy's", () => {
		const copy = 'b2b2b2b2b2b2b2b2b2b2';
		const { container } = digest(
			handBack({ committed: copy, proofs: [proof({ names: 'a1a1a1a9c8d7e6' })] })
		);
		expect(container.textContent).toContain(copy);
		const [line] = lines(container);
		expect(line.textContent).toContain('commit a1a1a1a is on dev');
		expect(line.textContent).not.toContain('a1a1a1a9');
		expect(line.textContent).not.toContain('b2b2b2b');
	});

	it('two ids named and one found shows one line', () => {
		const task = handBack({ proofs: [proof()] });
		expect(task.ready_for_you).toMatch(/a1a1a1a and b2b2b2b/);
		const { container } = digest(task);
		const found = lines(container);
		expect(found).toHaveLength(1);
		expect(found[0].textContent).toContain('commit a1a1a1a is on dev');
		expect(found[0].textContent).not.toContain('b2b2b2b');
		expect(container.textContent).toContain(task.ready_for_you);
	});

	it('a proof with no branch or no id draws no line, next to one that has both', () => {
		const half = [proof({ branch: '' }), proof({ names: '  ' })];
		const { container } = digest(handBack({ proofs: [...half, proof()] }));
		expect(lines(container).map((p) => p.textContent)).toEqual([
			`commit a1a1a1a is on dev · eng-100-exporter · ${day(AT)}`
		]);
	});

	it('a task whose proofs are all unshowable renders as a task with none', () => {
		const none = digest(handBack()).container.innerHTML;
		cleanup();
		const half = digest(
			handBack({ proofs: [proof({ branch: '' }), proof({ names: '', branch: ' ' })] })
		).container;
		expect(lines(half)).toHaveLength(0);
		expect(half.innerHTML).toBe(none);
		cleanup();
		const bare = { ...handBack({ ready_for_you: '' }) };
		const before = digest(bare).container.innerHTML;
		cleanup();
		const unshown = digest({ ...bare, proofs: [proof({ branch: '' })] }).container.innerHTML;
		expect(unshown).toBe(before);
		expect(unshown).not.toContain('Handed back to you');
	});

	it('no proof, no line', () => {
		const { container } = digest(handBack());
		expect(lines(container)).toHaveLength(0);
		expect(container.textContent).toContain('Copy a1a1a1a and b2b2b2b to dev.');
	});
});

describe('NeedsYou proof lines', () => {
	it("a handed-back item with a proof is still listed and shows the line as plain text, no link inside the item's link", () => {
		const bare = needs(handBack());
		const before = {
			href: bare.container.querySelector('a')!.getAttribute('href'),
			text: bare.container.querySelector('[data-need-text]')!.textContent,
			where: bare.container.querySelector('[data-need-where]')!.textContent,
			word: bare.container.querySelector('[data-need-word]')!.textContent
		};
		expect(lines(bare.container)).toHaveLength(0);
		cleanup();

		const { container } = needs(handBack({ proofs: [proof()] }));
		expect(container.querySelectorAll('li')).toHaveLength(1);
		const link = container.querySelector('a')!;
		expect(container.querySelectorAll('a')).toHaveLength(1);
		expect(link.getAttribute('href')).toBe(before.href);
		expect(link.querySelector('[data-need-text]')!.textContent).toBe(before.text);
		expect(link.querySelector('[data-need-where]')!.textContent).toBe(before.where);
		expect(link.querySelector('[data-need-word]')!.textContent).toBe(before.word);
		expect(container.textContent).toContain('1 in all Works, oldest first');
		const found = lines(container);
		expect(found).toHaveLength(1);
		expect(link.contains(found[0])).toBe(true);
		expect(found[0].textContent).toBe(
			`commit a1a1a1a is on dev · eng-100-exporter · ${day(AT)}`
		);
		expect(found[0].children).toHaveLength(0);
		expect(container.querySelector('a a')).toBeNull();
	});

	it('a proof with no branch or no id draws no line, next to one that has both', () => {
		const half = [proof({ branch: '' }), proof({ names: '  ' })];
		for (const expanded of [false, true]) {
			const { container } = needs(handBack({ proofs: [...half, proof()] }), expanded);
			expect(lines(container).map((p) => p.textContent)).toEqual([
				`commit a1a1a1a is on dev · eng-100-exporter · ${day(AT)}`
			]);
			cleanup();
		}
	});

	it('an item whose proofs are all unshowable renders as an item with none', () => {
		const half = [proof({ branch: '' }), proof({ names: '', branch: ' ' })];
		for (const expanded of [false, true]) {
			const none = needs(handBack(), expanded).container.innerHTML;
			cleanup();
			const { container } = needs(handBack({ proofs: half }), expanded);
			expect(lines(container)).toHaveLength(0);
			expect(container.innerHTML).toBe(none);
			cleanup();
		}
	});

	it('an expanded item shows the line too', () => {
		const { container } = needs(handBack({ proofs: [proof()] }), true);
		expect(lines(container)).toHaveLength(1);
		expect(container.querySelector('a a')).toBeNull();
	});

	it('an item with no task, or a task with no proofs, shows no line', () => {
		const withTask = needs(handBack());
		expect(lines(withTask.container)).toHaveLength(0);
		cleanup();
		const steps = render(NeedsYou, {
			props: { items: needItems(WORK), scopeLabel: 'all Works', now: NOW }
		});
		expect(steps.container.querySelectorAll('li').length).toBeGreaterThan(0);
		expect(lines(steps.container)).toHaveLength(0);
	});

	it('a Left to you item of the same task shows no line', () => {
		const task = handBack({
			ready_for_you: '',
			open: ['Keep the old reader, or delete it?'],
			proofs: [proof()]
		});
		const { container } = needs(task);
		expect(container.querySelector('[data-need-word]')!.textContent).toBe('Left to you');
		expect(lines(container)).toHaveLength(0);
	});
});

describe('hand-back proofs', () => {
	it('neither says "done"', () => {
		const task = handBack({ proofs: [proof(), proof({ names: 'b2b2b2b', way: 'timing' })] });
		const a = digest(task).container;
		expect(lines(a)).toHaveLength(2);
		expect(a.textContent).not.toMatch(/done/i);
		cleanup();
		const b = needs(task).container;
		expect(lines(b)).toHaveLength(2);
		expect(b.textContent).not.toMatch(/done/i);
		cleanup();
		const c = needs(task, true).container;
		expect(lines(c)).toHaveLength(2);
		expect(c.textContent).not.toMatch(/done/i);
	});

	it('the hand-back stays listed whatever its proofs', () => {
		const all = handBack({
			proofs: [proof(), proof({ names: 'b2b2b2b', branch: 'main' })]
		});
		const { container } = needs(all);
		expect(container.querySelectorAll('li')).toHaveLength(1);
		expect(container.querySelector('[data-need-word]')!.textContent).toBe('Handed back');
		expect(container.querySelector('[data-need-text]')!.textContent).toBe(all.ready_for_you);
		expect(container.textContent).toContain('1 in all Works, oldest first');
	});
});
