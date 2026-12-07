import type { Work } from '$lib/api-types';

/** The answer for one made-up Work, as the API serves it; the exporter and infra peers are linked sessions. */
export const WORK: Work = {
	key: 'ENG-100',
	title: 'Nightly export for large accounts',
	url: 'https://linear.app/x/issue/ENG-100',
	lead: 'export-lead',
	lead_session: '0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d',
	lead_state: 'idle',
	opened: '2026-11-30',
	closed: '',
	tickets: [
		{
			key: 'ENG-101',
			repo: 'collector',
			title: 'Collector: write row files per account',
			status: 'In Review',
			branches: [
				{
					name: 'sam/eng-101-row-files',
					repo: 'collector',
					where: '',
					pr: 'PR #41 open',
					linked: false
				}
			],
			links: [],
			karma_ticket: null
		},
		{
			key: 'ENG-102',
			repo: 'exporter',
			title: 'Exporter: read row files in batches',
			status: 'In Review',
			branches: [
				{
					name: 'sam/eng-102-batches',
					repo: 'exporter',
					where: '',
					pr: 'PR #17 open',
					linked: false
				}
			],
			links: [],
			karma_ticket: null
		},
		{
			key: 'ENG-103',
			repo: 'scheduler',
			title: 'Scheduler: start the export after the collector ends',
			status: 'Done',
			branches: [
				{
					name: 'sam/eng-103-start',
					repo: 'scheduler',
					where: '',
					pr: 'PR #88 merged',
					linked: false
				}
			],
			links: [],
			karma_ticket: null
		},
		{
			key: 'ENG-104',
			repo: 'infra',
			title: 'Infra: export bucket and job role',
			status: 'In Review',
			branches: [
				{
					name: 'sam/eng-104-bucket',
					repo: 'infra',
					where: '',
					pr: 'PR #230 open',
					linked: false
				}
			],
			links: [],
			karma_ticket: null
		},
		{
			key: 'ENG-105',
			repo: 'infra',
			title: 'Infra: raise job memory',
			status: 'Backlog',
			branches: [],
			links: [],
			karma_ticket: null
		}
	],
	peers: [
		{
			repo: 'collector',
			name: 'eng-100-collector',
			bg_id: '',
			session_id: '11111111-2222-3333-4444-555555555555',
			state: 'idle',
			needs: '',
			asked: '',
			asked_by: '',
			asked_at: '',
			replied: '',
			replied_at: '',
			routine: [],
			session: null
		},
		{
			repo: 'exporter',
			name: 'eng-100-exporter',
			bg_id: '',
			session_id: '22222222-2222-3333-4444-555555555555',
			state: 'busy',
			needs: '',
			asked: '',
			asked_by: '',
			asked_at: '',
			replied: '',
			replied_at: '',
			routine: [
				{ name: 'look', state: 'done', count: 12, at: '', on: '', since: '' },
				{ name: 'change', state: 'active', count: 5, at: '', on: '', since: '' }
			],
			session: {
				uuid: '22222222-2222-3333-4444-555555555555',
				project_encoded_name: '-x',
				title: null
			}
		},
		{
			repo: 'scheduler',
			name: 'eng-100-scheduler',
			bg_id: '',
			session_id: '33333333-2222-3333-4444-555555555555',
			state: 'stopped',
			needs: '',
			asked: '',
			asked_by: '',
			asked_at: '',
			replied: '',
			replied_at: '',
			routine: [],
			session: null
		},
		{
			repo: 'infra',
			name: 'eng-100-infra',
			bg_id: '',
			session_id: '44444444-2222-3333-4444-555555555555',
			state: 'idle',
			needs: '',
			asked: '',
			asked_by: '',
			asked_at: '',
			replied: '',
			replied_at: '',
			routine: [],
			session: {
				uuid: '44444444-2222-3333-4444-555555555555',
				project_encoded_name: '-x',
				title: null
			}
		}
	],
	brief: {
		before: 'An export of a large account times out and the customer gets nothing.',
		after: "A large account's export finishes overnight in the same format as a small one.",
		at: '2026-11-30T15:00:00Z'
	},
	parts: [
		{
			repo: 'collector',
			part: 'Collects the rows',
			feeds: [{ repo: 'exporter', label: 'row files' }]
		},
		{
			repo: 'scheduler',
			part: 'Starts the export',
			feeds: [{ repo: 'exporter', label: 'start signal' }]
		},
		{
			repo: 'infra',
			part: 'Provides the bucket and the job',
			feeds: [{ repo: 'exporter', label: 'the job it runs on' }]
		},
		{ repo: 'exporter', part: 'Writes the export', feeds: [] }
	],
	tasks: [
		{
			id: 't1',
			repo: 'exporter',
			ticket: 'ENG-102',
			asked_by: 'export-lead',
			asked_at: '2026-12-01T09:00:00Z',
			answered_at: '2026-12-01T09:40:00Z',
			title: 'Read row files in batches of 500',
			goal: 'A large account runs out of memory when every row file is read at once.',
			need: 'Read in batches.\nKeep the output byte-for-byte the same.',
			outcome: 'DONE: The exporter reads row files in batches of 500.',
			changed: 'reader.py +40/-12',
			tests: 'pytest -q -> 58 passed',
			committed: 'abc1234',
			not_verified: 'A run on an account over 2 GB.',
			ready_for_you: '',
			cut: false,
			has_text: true
		},
		{
			id: 't2',
			repo: 'infra',
			ticket: 'ENG-104',
			asked_by: 'export-lead',
			asked_at: '2026-12-01T11:30:00Z',
			answered_at: '',
			title: 'Add the export bucket',
			goal: '',
			need: '',
			outcome: '',
			changed: '',
			tests: '',
			committed: '',
			not_verified: '',
			ready_for_you: '',
			cut: false,
			has_text: true
		}
	],
	decisions: [
		{
			id: 'd1',
			kind: 'choice',
			raw_kind: '',
			who: 'user',
			at: '2026-11-30T15:00:00Z',
			repo: '',
			ticket: '',
			task: '',
			files: [],
			question: 'One bucket per environment, or one per account?',
			text: 'One bucket per environment, not per account.',
			replaces: '',
			derived: true
		},
		{
			id: 'd2',
			kind: 'rule',
			raw_kind: '',
			who: 'lead',
			at: '2026-11-30T15:05:00Z',
			repo: '',
			ticket: '',
			task: '',
			files: [],
			question: '',
			text: 'Nothing in prod until the dev export matches.',
			replaces: '',
			derived: false
		},
		{
			id: 'd3',
			kind: 'agreement',
			raw_kind: '',
			who: 'lead',
			at: '2026-11-30T16:00:00Z',
			repo: '',
			ticket: '',
			task: '',
			files: [],
			question: '',
			text: 'Row files are JSON lines, one file per 10,000 rows.',
			replaces: '',
			derived: false
		},
		{
			id: 'd4',
			kind: 'design_call',
			raw_kind: '',
			who: 'peer',
			at: '2026-12-01T09:40:00Z',
			repo: 'exporter',
			ticket: 'ENG-102',
			task: '',
			files: ['reader.py'],
			question: '',
			text: 'Batches of 500, not 1,000: memory stayed under 400 MB.',
			replaces: '',
			derived: false
		},
		{
			id: 'd5',
			kind: 'choice',
			raw_kind: '',
			who: 'user',
			at: '2026-12-01T13:00:00Z',
			repo: '',
			ticket: '',
			task: '',
			files: [],
			question: '',
			text: 'One bucket per account after all.',
			replaces: 'd1',
			derived: false
		}
	],
	steps: [
		{
			id: 's1',
			kind: 'action',
			raw_kind: '',
			repo: 'infra',
			ticket: 'ENG-104',
			to_repo: '',
			owner_kind: 'peer',
			owner_name: '',
			raw_owner: '',
			state: 'done',
			raw_state: '',
			after: [],
			text: 'Push the bucket change to dev',
			evidence: 'pushed dev 9f8e7d6',
			at: '2026-12-01T11:45:00Z',
			added_at: '',
			recipient: '',
			draft: '',
			command: '',
			ready: false
		},
		{
			id: 's2',
			kind: 'handoff',
			raw_kind: '',
			repo: 'collector',
			ticket: 'ENG-101',
			to_repo: 'exporter',
			owner_kind: 'peer',
			owner_name: '',
			raw_owner: '',
			state: 'proven',
			raw_state: '',
			after: [],
			text: 'Row files move to JSON lines',
			evidence: 'exporter abc1234 reads the new files',
			at: '2026-12-01T09:45:00Z',
			added_at: '',
			recipient: '',
			draft: '',
			command: '',
			ready: false
		},
		{
			id: 's3',
			kind: 'handoff',
			raw_kind: '',
			repo: 'infra',
			ticket: '',
			to_repo: 'scheduler',
			owner_kind: 'peer',
			owner_name: '',
			raw_owner: '',
			state: 'done',
			raw_state: '',
			after: [],
			text: 'The job is renamed export-large',
			evidence: '',
			at: '2026-12-01T10:30:00Z',
			added_at: '',
			recipient: '',
			draft: '',
			command: '',
			ready: false
		},
		{
			id: 's4',
			kind: 'approval',
			raw_kind: '',
			repo: 'infra',
			ticket: 'ENG-104',
			to_repo: '',
			owner_kind: 'user',
			owner_name: '',
			raw_owner: '',
			state: 'proposed',
			raw_state: '',
			after: ['s1'],
			text: 'Apply the bucket change in staging',
			evidence: '',
			at: '2026-12-01T12:00:00Z',
			added_at: '',
			recipient: '',
			draft: '',
			command: 'local-agent work approve ENG-100 s4',
			ready: true
		},
		{
			id: 's5',
			kind: 'message',
			raw_kind: '',
			repo: 'infra',
			ticket: 'ENG-104',
			to_repo: '',
			owner_kind: 'user',
			owner_name: '',
			raw_owner: '',
			state: 'proposed',
			raw_state: '',
			after: ['s4'],
			text: 'Ask Sam to apply the bucket change in prod',
			evidence: '',
			at: '2026-12-01T12:00:00Z',
			added_at: '',
			recipient: 'Sam',
			draft: 'Sam, could you apply the export bucket change in prod? The plan is 2 to add.',
			command: '',
			ready: false
		},
		{
			id: 's6',
			kind: 'decision',
			raw_kind: '',
			repo: 'collector',
			ticket: 'ENG-101',
			to_repo: '',
			owner_kind: 'user',
			owner_name: '',
			raw_owner: '',
			state: 'proposed',
			raw_state: '',
			after: [],
			text: 'Keep failing the run on an empty row file, or skip it?',
			evidence: '',
			at: '2026-12-01T10:00:00Z',
			added_at: '',
			recipient: '',
			draft: '',
			command: '',
			ready: true
		},
		{
			id: 's7',
			kind: 'check',
			raw_kind: '',
			repo: '',
			ticket: '',
			to_repo: '',
			owner_kind: 'lead',
			owner_name: '',
			raw_owner: '',
			state: 'proposed',
			raw_state: '',
			after: [],
			text: 'A 5 GB account exports in under 2 hours',
			evidence: '',
			at: '2026-11-30T16:00:00Z',
			added_at: '',
			recipient: '',
			draft: '',
			command: '',
			ready: true
		},
		{
			id: 's8',
			kind: 'check',
			raw_kind: '',
			repo: '',
			ticket: '',
			to_repo: '',
			owner_kind: 'lead',
			owner_name: '',
			raw_owner: '',
			state: 'proven',
			raw_state: '',
			after: [],
			text: 'Small accounts export exactly as before',
			evidence: 'run 4411: same bytes as before',
			at: '2026-12-01T08:00:00Z',
			added_at: '',
			recipient: '',
			draft: '',
			command: '',
			ready: false
		},
		{
			id: 's9',
			kind: 'merge',
			raw_kind: '',
			repo: 'scheduler',
			ticket: 'ENG-103',
			to_repo: '',
			owner_kind: 'user',
			owner_name: '',
			raw_owner: '',
			state: 'done',
			raw_state: '',
			after: [],
			text: 'Merge the scheduler change',
			evidence: 'PR #88 merged',
			at: '2026-12-01T07:00:00Z',
			added_at: '',
			recipient: '',
			draft: '',
			command: '',
			ready: false
		},
		{
			id: 's10',
			kind: 'action',
			raw_kind: '',
			repo: 'infra',
			ticket: 'ENG-104',
			to_repo: '',
			owner_kind: 'person',
			owner_name: 'Sam',
			raw_owner: '',
			state: 'proposed',
			raw_state: '',
			after: ['s5'],
			text: 'Apply the bucket change in prod',
			evidence: '',
			at: '2026-12-01T12:00:00Z',
			added_at: '',
			recipient: '',
			draft: '',
			command: '',
			ready: false
		}
	],
	dev_log: [
		{
			at: '2026-12-01T11:45:00Z',
			repo: 'infra',
			text: 'Pushed the bucket change to dev (9f8e7d6)',
			step: 's1',
			tool: ''
		},
		{
			at: '2026-12-01T09:50:00Z',
			repo: 'collector',
			text: 'Deployed the collector to dev',
			step: '',
			tool: ''
		}
	],
	next_known: true,
	problems: [],
	lead_session_ref: null
};

/** The same Work as local-agent reports it before anything is recorded: no brief, parts, tasks, decisions or steps. */
export function unrecorded(): Work {
	const copy: Work = JSON.parse(JSON.stringify(WORK));
	return {
		...copy,
		brief: null,
		parts: [],
		tasks: [],
		decisions: [],
		steps: [],
		dev_log: [],
		next_known: false,
		problems: []
	};
}
