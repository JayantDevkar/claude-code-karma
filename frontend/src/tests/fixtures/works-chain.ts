import type {
	AskLine,
	RepoCredit,
	Work,
	WorkAsks,
	WorkAssumption,
	WorkBranch,
	WorkCommit,
	WorkHandover,
	WorkPeer,
	WorkSession,
	WorkStage,
	WorkStepRec,
	WorkTask,
	WorkTicket
} from '$lib/api-types';

const sha = (c: string) => c.repeat(40);
const uuid = (c: string) =>
	`${c.repeat(8)}-${c.repeat(4)}-4${c.repeat(3)}-8${c.repeat(3)}-${c.repeat(12)}`;
/** A midday UTC time in December 2026, so its local date is the same in most time zones */
const at = (day: number, hour = 12) =>
	`2026-12-${String(day).padStart(2, '0')}T${String(hour).padStart(2, '0')}:00:00Z`;

/** The session ids of the fixtures */
export const IDS = {
	lead: uuid('1'),
	collector: uuid('2'),
	exporter: uuid('3'),
	exporterFirst: uuid('4'),
	spare: uuid('5'),
	stranger: uuid('9'),
	schedLead: uuid('6'),
	schedNight: uuid('7'),
	reportLead: uuid('a'),
	reportExporter: uuid('b')
};

const stage = (name: string, iso: string, over: Partial<WorkStage> = {}): WorkStage => ({
	stage: name,
	at: iso,
	at_kind: 'reached',
	lost: false,
	...over
});

const branch = (name: string, repo: string, over: Partial<WorkBranch> = {}): WorkBranch => ({
	name,
	repo,
	where: '',
	pr: '',
	linked: false,
	stages: [],
	...over
});

const commit = (
	over: Partial<WorkCommit> & Pick<WorkCommit, 'repo' | 'sha' | 'ticket'>
): WorkCommit => {
	const c: WorkCommit = {
		id: '',
		at: '',
		subject: '',
		branches: [],
		copied_from: '',
		found: 'here',
		raw_found: '',
		way: 'output',
		raw_way: '',
		session: '',
		who: '',
		...over
	};
	return { ...c, id: over.id ?? `${c.repo}:${c.sha}:${c.ticket}` };
};

const ticket = (
	over: Partial<WorkTicket> & Pick<WorkTicket, 'key' | 'repo' | 'title'>
): WorkTicket => {
	const t: WorkTicket = {
		status: '',
		branches: [],
		links: [],
		karma_ticket: null,
		unread: false,
		reached: '',
		stages: [],
		kept_branches: [],
		commits: [],
		commit_count: 0,
		...over
	};
	return { ...t, commit_count: over.commit_count ?? t.commits.length };
};

const session = (
	over: Partial<WorkSession> & Pick<WorkSession, 'id' | 'name' | 'how'>
): WorkSession => ({
	raw_how: '',
	repo: '',
	replaced_at: '',
	reads_decisions: false,
	leads: false,
	commits: 0,
	timing: 0,
	ref: null,
	...over
});

const peer = (repo: string, name: string, session_id: string, state: string): WorkPeer => ({
	repo,
	name,
	bg_id: '',
	session_id,
	state,
	needs: '',
	asked: '',
	asked_by: '',
	asked_at: '',
	replied: '',
	replied_at: '',
	tasks: 0,
	answered: 0,
	doing: '',
	since: '',
	routine: [],
	session: null
});

const credit = (
	repo: string,
	sessionId: string,
	who: string,
	commits: number,
	timing: number,
	last_at: string
): RepoCredit => ({ repo, session: sessionId, who, commits, timing, last_at });

const step = (
	over: Partial<WorkStepRec> & Pick<WorkStepRec, 'id' | 'kind' | 'text'>
): WorkStepRec => ({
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
	evidence: '',
	at: '',
	added_at: '',
	recipient: '',
	draft: '',
	command: '',
	ready: false,
	claim_how: '',
	claim_by: '',
	claim_at: '',
	...over
});

/** A question line the lead asks the user */
export const askLine = (n: number, text: string, more: Partial<AskLine> = {}): AskLine => ({
	n,
	sort: 'decide',
	text,
	to: '',
	draft: '',
	pick: '',
	pick_why: '',
	first_at: '',
	read: true,
	...more
});

export const asks = (lines: AskLine[], more: Partial<WorkAsks> = {}): WorkAsks => ({
	at: '',
	session: '',
	wrapped: false,
	lines,
	...more
});

/** A handover that is there, with nothing in it yet */
export const handover = (more: Partial<WorkHandover> = {}): WorkHandover => ({
	present: true,
	wrapped: false,
	at: '',
	session: '',
	who: '',
	went_on: '',
	next: [],
	newer: null,
	rules: [],
	...more
});

export const assumption = (
	handle: string,
	state: string,
	more: Partial<WorkAssumption> = {}
): WorkAssumption => ({
	key: handle.toLowerCase(),
	handle,
	author: '',
	text: `The ${handle} assumption`,
	was: '',
	state,
	raw_state: '',
	how: '',
	at: '',
	...more
});

const task = (over: Partial<WorkTask> & Pick<WorkTask, 'id' | 'repo' | 'ticket'>): WorkTask => ({
	asked_by: '',
	asked_at: '',
	answered_at: '',
	title: '',
	goal: '',
	need: '',
	outcome: '',
	changed: '',
	tests: '',
	committed: '',
	not_verified: '',
	ready_for_you: '',
	tag: 'TASK',
	grounding: '',
	session: '',
	session_ref: null,
	extra: [],
	open: [],
	cut: false,
	has_text: false,
	proofs: [],
	...over
});

const work = (
	over: Partial<Work> & Pick<Work, 'key' | 'title' | 'lead' | 'lead_session'>
): Work => ({
	url: '',
	lead_state: null,
	opened: '2026-12-01',
	closed: '',
	tickets: [],
	peers: [],
	brief: null,
	parts: [],
	tasks: [],
	decisions: [],
	steps: [],
	dev_log: [],
	next_known: false,
	problems: [],
	lead_session_ref: null,
	read: 'none',
	sessions: [],
	unknown_commits: 0,
	repo_credits: [],
	dropped: [],
	repo_last: [],
	lead_busy: false,
	lead_reads_decisions: null,
	asks: null,
	handover: null,
	assumptions: [],
	flags: null,
	lead_cwd: '',
	can_continue: false,
	continue_why: '',
	...over
});

const ref = (uuidValue: string, title: string) => ({
	uuid: uuidValue,
	project_encoded_name: '-Users-sam-export',
	title
});

const collectorCommits = [
	commit({
		repo: 'collector',
		sha: sha('d'),
		ticket: 'ENG-101',
		at: at(4, 10),
		subject: 'Emit one rollup per source',
		session: IDS.collector,
		who: 'eng-100-collector'
	}),
	commit({
		repo: 'collector',
		sha: sha('c'),
		ticket: 'ENG-101',
		at: at(3, 15),
		subject: 'Add the rollup writer',
		session: IDS.collector,
		who: 'eng-100-collector'
	}),
	commit({
		repo: 'collector',
		sha: sha('b'),
		ticket: 'ENG-101',
		at: at(3, 9),
		subject: 'Add the rollup schema',
		session: IDS.collector,
		who: 'eng-100-collector'
	}),
	commit({
		repo: 'collector',
		sha: sha('a'),
		ticket: 'ENG-101',
		at: at(2, 11),
		subject: 'Start the rollup topic',
		session: IDS.collector,
		who: 'eng-100-collector'
	})
];

const readCommit = commit({
	repo: 'exporter',
	sha: sha('f'),
	ticket: 'ENG-102',
	at: at(5, 15),
	subject: 'Read rollups in batches',
	found: 'rewritten',
	session: IDS.exporter,
	who: 'eng-100-exporter'
});

const exporterCommits = [
	commit({
		repo: 'exporter',
		sha: sha('a'),
		ticket: 'ENG-102',
		at: at(6, 11),
		subject: 'Write the export in one pass',
		session: IDS.exporter,
		who: 'eng-100-exporter'
	}),
	commit({
		repo: 'exporter',
		sha: sha('e'),
		ticket: 'ENG-102',
		at: at(6, 9),
		subject: 'Read rollups in batches',
		branches: ['dev'],
		copied_from: readCommit.sha,
		session: IDS.exporter,
		who: 'eng-100-exporter'
	}),
	readCommit,
	commit({
		repo: 'exporter',
		sha: sha('6'),
		ticket: 'ENG-102',
		at: at(4, 10),
		subject: 'Parse the rollup topic',
		session: IDS.exporter,
		who: 'eng-100-exporter'
	}),
	commit({
		repo: 'exporter',
		sha: sha('7'),
		ticket: 'ENG-102',
		at: at(3, 11),
		subject: 'Add the export reader',
		session: IDS.exporter,
		who: 'eng-100-exporter'
	})
];

const scheduleCommits = [
	commit({
		repo: 'exporter',
		sha: sha('1'),
		ticket: 'ENG-103',
		at: at(6, 8),
		subject: 'Run the export every hour',
		session: IDS.lead,
		who: 'export-lead'
	}),
	commit({
		repo: 'exporter',
		sha: sha('2'),
		ticket: 'ENG-103',
		at: at(5, 14),
		subject: 'Add the schedule table',
		way: 'timing',
		session: IDS.lead,
		who: 'export-lead'
	}),
	commit({
		repo: 'exporter',
		sha: sha('3'),
		ticket: 'ENG-103',
		at: at(5, 10),
		subject: 'Wire the timer',
		way: 'none'
	}),
	commit({
		repo: 'exporter',
		sha: sha('4'),
		ticket: 'ENG-103',
		at: at(5, 9),
		subject: 'Pair on the timer test',
		way: 'other',
		raw_way: 'pairing',
		session: IDS.spare,
		who: 'sam-spare'
	})
];

const retryCommits = [
	commit({
		repo: 'exporter',
		sha: sha('8'),
		ticket: 'ENG-104',
		at: at(7, 12),
		subject: 'Retry when the file is short',
		session: IDS.stranger
	})
];

const tidyCommit = commit({
	repo: 'collector',
	sha: sha('0'),
	ticket: '',
	at: at(7, 10),
	subject: 'Tidy the rollup config',
	session: IDS.collector,
	who: 'eng-100-collector'
});
const queueCommit = commit({
	repo: 'infra',
	sha: sha('9'),
	ticket: '',
	at: at(3, 13),
	subject: 'Add the export queue and bucket',
	session: IDS.lead,
	who: 'export-lead'
});

/** A Work the record keeps the whole chain for: three repos, every kind of credit and stage */
export const KEPT: Work = work({
	key: 'ENG-100',
	title: 'Hourly counts export',
	url: 'https://linear.app/x/issue/ENG-100',
	lead: 'export-lead',
	lead_session: IDS.lead,
	lead_state: 'idle',
	read: 'kept',
	lead_reads_decisions: true,
	tickets: [
		ticket({
			key: 'ENG-101',
			repo: 'collector',
			title: 'Emit hourly rollups',
			reached: 'main',
			stages: [
				stage('branch', at(2)),
				stage('pr', at(3)),
				stage('dev', at(4)),
				stage('main', at(5))
			],
			kept_branches: [
				{
					name: 'sam/eng-101-rollups',
					repo: 'collector',
					pr: 'PR #41 merged',
					mark: 'gone',
					gone_at: at(6),
					stages: [
						stage('branch', at(2)),
						stage('pr', at(3)),
						stage('dev', at(4)),
						stage('main', at(5))
					]
				}
			],
			commits: collectorCommits
		}),
		ticket({
			key: 'ENG-102',
			repo: 'exporter',
			title: 'Read rollups, write export file',
			reached: 'pr',
			stages: [
				stage('branch', at(3)),
				stage('pr', at(4)),
				stage('dev', at(6), { lost: true })
			],
			branches: [
				branch('sam/eng-102-read', 'exporter', {
					pr: 'PR #17 open',
					stages: [stage('branch', at(3)), stage('pr', at(4))]
				}),
				branch('sam/eng-102-write', 'exporter', {
					pr: 'PR #19 open',
					stages: [
						stage('branch', at(5)),
						stage('pr', at(6)),
						stage('dev', at(6), { lost: true })
					]
				})
			],
			commits: exporterCommits
		}),
		ticket({
			key: 'ENG-103',
			repo: 'exporter',
			title: 'Hourly schedule for the export',
			reached: 'dev',
			stages: [stage('branch', at(5)), stage('dev', at(6))],
			branches: [
				branch('sam/eng-103-schedule', 'exporter', {
					stages: [stage('branch', at(5)), stage('dev', at(6))]
				})
			],
			commits: scheduleCommits
		}),
		ticket({
			key: 'ENG-104',
			repo: 'exporter',
			title: 'Retry on a partial file',
			reached: 'branch',
			stages: [stage('branch', at(7), { at_kind: 'first_seen' })],
			branches: [
				branch('sam/eng-104-retry', 'exporter', {
					stages: [stage('branch', at(7), { at_kind: 'first_seen' })]
				}),
				branch('sam/eng-104-limits', 'infra', { linked: true })
			],
			kept_branches: [
				{
					name: 'sam/eng-104-retry-v1',
					repo: 'exporter',
					pr: '',
					mark: 'history',
					gone_at: '',
					stages: [stage('branch', at(6))]
				}
			],
			commits: retryCommits
		})
	],
	peers: [
		peer('collector', 'eng-100-collector', IDS.collector, 'idle'),
		peer('exporter', 'eng-100-exporter', IDS.exporter, 'busy')
	],
	sessions: [
		session({
			id: IDS.lead,
			name: 'export-lead',
			how: 'lead',
			leads: true,
			reads_decisions: true,
			commits: 3,
			timing: 1,
			ref: ref(IDS.lead, 'Plan the hourly export')
		}),
		session({
			id: IDS.collector,
			name: 'eng-100-collector',
			how: 'agent',
			repo: 'collector',
			reads_decisions: true,
			commits: 5,
			ref: ref(IDS.collector, 'Collector rollups')
		}),
		session({
			id: IDS.exporter,
			name: 'eng-100-exporter',
			how: 'agent',
			repo: 'exporter',
			reads_decisions: true,
			commits: 4
		}),
		session({
			id: IDS.exporterFirst,
			name: 'eng-100-exporter-first',
			how: 'agent',
			repo: 'exporter',
			replaced_at: at(4, 8)
		}),
		session({ id: IDS.spare, name: 'sam-spare', how: 'other', raw_how: 'borrowed', commits: 1 })
	],
	unknown_commits: 1,
	repo_credits: [
		credit('collector', IDS.collector, 'eng-100-collector', 5, 0, at(7, 10)),
		credit('exporter', IDS.exporter, 'eng-100-exporter', 4, 0, at(6, 11)),
		credit('exporter', IDS.lead, 'export-lead', 2, 1, at(6, 8)),
		credit('exporter', IDS.spare, 'sam-spare', 1, 0, at(5, 9)),
		credit('exporter', IDS.stranger, '', 1, 0, at(7, 12)),
		credit('infra', IDS.lead, 'export-lead', 1, 0, at(3, 13))
	],
	dropped: [
		{ key: 'ENG-105', repo: 'infra', title: 'Queue and bucket for export', reached: 'dev' }
	],
	repo_last: [tidyCommit, retryCommits[0], queueCommit],
	parts: [
		{
			repo: 'collector',
			part: 'Emits an hourly rollup per source',
			feeds: [{ repo: 'exporter', label: 'rollup topic' }]
		},
		{ repo: 'exporter', part: 'Reads rollups, writes the export file', feeds: [] },
		{
			repo: 'infra',
			part: 'Queue and bucket for the export',
			feeds: [{ repo: 'exporter', label: 'queue and bucket' }]
		}
	],
	tasks: [
		task({
			id: 't1',
			repo: 'exporter',
			ticket: 'ENG-102',
			asked_by: 'export-lead',
			asked_at: at(5, 9),
			answered_at: at(6, 10),
			title: 'Read rollups in batches',
			outcome: 'DONE: The exporter reads rollups in batches.',
			committed: 'fffffff, aaaaaaa',
			session: IDS.exporter,
			has_text: true,
			proofs: [
				{
					names: 'fffffff',
					branch: 'dev',
					at: at(6, 9),
					who: 'eng-100-exporter',
					way: 'output',
					session: IDS.exporter,
					raw_way: ''
				}
			]
		})
	],
	steps: [
		step({
			id: 's1',
			kind: 'decision',
			repo: 'exporter',
			ticket: 'ENG-102',
			owner_kind: 'user',
			text: 'Keep the old reader behind a flag, or delete it?',
			ready: true,
			at: at(6, 10)
		}),
		step({
			id: 's2',
			kind: 'action',
			repo: 'infra',
			owner_kind: 'peer',
			text: 'Apply the queue and bucket to dev',
			ready: true,
			at: at(6, 11)
		}),
		step({
			id: 's3',
			kind: 'action',
			repo: 'exporter',
			ticket: 'ENG-103',
			text: 'Add the pause switch',
			after: ['s1'],
			at: at(6, 12)
		}),
		step({
			id: 's4',
			kind: 'check',
			text: 'An hourly export finishes in under 10 minutes',
			ready: true,
			at: at(2, 12)
		})
	],
	next_known: true,
	asks: asks(
		[
			askLine(1, 'Should the export split its files at 500 rows or at 5,000?', {
				pick: '500',
				pick_why: 'Smaller files finish inside the retry window.',
				first_at: '2026-12-10T16:05:00.000Z'
			}),
			askLine(2, "Run the hourly schedule on UTC or on each customer's time zone?", {
				first_at: '2026-12-11T09:20:00.000Z'
			}),
			askLine(3, 'Tell Sam the sample export is ready to try', {
				sort: 'send',
				to: 'Sam',
				draft: 'The sample export is ready. Could you try it on your side?',
				first_at: '2026-12-11T14:00:00.000Z'
			}),
			askLine(4, "The partner's upload limit is not written anywhere yet", {
				sort: '',
				first_at: '2026-12-11T17:30:00.000Z'
			})
		],
		{
			at: '2026-12-11T17:40:00.000Z',
			session: '66666666-6666-6666-6666-666666666666',
			wrapped: true
		}
	),
	handover: handover({
		wrapped: true,
		at: '2026-12-11T18:00:00.000Z',
		session: '66666666-6666-6666-6666-666666666666',
		who: 'export-lead',
		went_on: '2026-12-11T18:20:00.000Z',
		next: [
			'Open the pull request for the hourly schedule',
			'Ask Sam which file size the partner prefers'
		],
		newer: {
			at: '2026-12-12T08:10:00.000Z',
			who: 'export-night',
			next: ['Run the export on the sample file again']
		},
		rules: [
			{
				id: 'r1',
				who: 'Sam',
				at: '2026-12-08T12:00:00.000Z',
				text: "Never run the export against the partner's live endpoint"
			},
			{
				id: 'r2',
				who: 'Sam',
				at: '2026-12-09T15:30:00.000Z',
				text: 'Ask before changing the file name format'
			}
		]
	}),
	assumptions: [
		assumption('A1', 'not checked', {
			author: 'export-lead',
			text: 'The collector writes one rollup on the hour, every hour',
			at: '2026-12-09T10:00:00.000Z'
		}),
		assumption('A2', 'checked', {
			author: 'export-lead',
			text: 'The partner accepts files up to 50 MB',
			how: "Read the limit in the partner's upload guide",
			at: '2026-12-10T11:30:00.000Z'
		}),
		assumption('A3', 'corrected', {
			author: 'export-night',
			text: 'The partner reads times in UTC',
			was: "The partner reads times in each customer's time zone",
			how: "Sam confirmed it in the partner's support chat",
			at: '2026-12-11T08:45:00.000Z'
		})
	]
});

/** The same Work with n tickets in a repo: its own first, then copies of its first ticket's stages under new keys */
export function manyTickets(base: Work, repo: string, n: number): Work {
	const own = base.tickets.filter((t) => t.repo === repo);
	const model = own[0] ?? ticket({ key: '', repo, title: '' });
	const extra = Array.from({ length: Math.max(0, n - own.length) }, (_, i) =>
		ticket({
			key: `ENG-${200 + i}`,
			repo,
			title: `Extra ticket ${i + 1}`,
			unread: model.unread,
			reached: model.reached,
			stages: model.stages
		})
	);
	const dropped = new Set(own.slice(n));
	return { ...base, tickets: [...base.tickets.filter((t) => !dropped.has(t)), ...extra] };
}

/** A one-repo Work whose lead changed and is not read */
export const ONE_REPO: Work = work({
	key: 'ENG-140',
	title: 'Scheduler clean-up',
	lead: 'sched-night',
	lead_session: IDS.schedNight,
	lead_state: 'busy',
	lead_busy: true,
	lead_reads_decisions: false,
	read: 'kept',
	tickets: [
		ticket({
			key: 'ENG-141',
			repo: 'scheduler',
			title: 'Drop the legacy cron table',
			reached: 'main',
			stages: [
				stage('branch', at(2)),
				stage('pr', at(3)),
				stage('dev', at(3)),
				stage('main', at(3))
			],
			kept_branches: [
				{
					name: 'sam/eng-141-cron',
					repo: 'scheduler',
					pr: 'PR #5 merged',
					mark: 'gone',
					gone_at: at(4),
					stages: [stage('branch', at(2)), stage('main', at(3))]
				}
			],
			commits: [
				commit({
					repo: 'scheduler',
					sha: sha('b'),
					ticket: 'ENG-141',
					at: at(2, 14),
					subject: 'Remove the legacy table',
					session: IDS.schedLead,
					who: 'sched-lead'
				}),
				commit({
					repo: 'scheduler',
					sha: sha('a'),
					ticket: 'ENG-141',
					at: at(2, 9),
					subject: 'Stop reading the legacy table',
					session: IDS.schedLead,
					who: 'sched-lead'
				})
			]
		}),
		ticket({
			key: 'ENG-142',
			repo: 'scheduler',
			title: 'One retry policy',
			reached: 'main',
			stages: [
				stage('branch', at(3)),
				stage('pr', at(4)),
				stage('dev', at(4)),
				stage('main', at(5))
			],
			commits: [
				commit({
					repo: 'scheduler',
					sha: sha('d'),
					ticket: 'ENG-142',
					at: at(4, 14),
					subject: 'Use one retry policy',
					session: IDS.schedLead,
					who: 'sched-lead'
				}),
				commit({
					repo: 'scheduler',
					sha: sha('c'),
					ticket: 'ENG-142',
					at: at(3, 10),
					subject: 'List the retry policies',
					session: IDS.schedLead,
					who: 'sched-lead'
				})
			]
		}),
		ticket({
			key: 'ENG-143',
			repo: 'scheduler',
			title: 'Timezone-safe next run',
			reached: 'dev',
			stages: [stage('branch', at(5)), stage('pr', at(6)), stage('dev', at(7))],
			branches: [
				branch('sam/eng-143-clock', 'scheduler', {
					pr: 'PR #9 open',
					stages: [stage('branch', at(5)), stage('pr', at(6)), stage('dev', at(7))]
				})
			],
			commits: [
				commit({
					repo: 'scheduler',
					sha: sha('3'),
					ticket: 'ENG-143',
					at: at(7, 9),
					subject: 'Fix the clock-change edge',
					session: IDS.schedNight,
					who: 'sched-night'
				}),
				commit({
					repo: 'scheduler',
					sha: sha('2'),
					ticket: 'ENG-143',
					at: at(6, 15),
					subject: 'Test the next run across a clock change',
					way: 'timing',
					session: IDS.schedLead,
					who: 'sched-lead'
				}),
				commit({
					repo: 'scheduler',
					sha: sha('1'),
					ticket: 'ENG-143',
					at: at(5, 11),
					subject: 'Compute the next run in UTC',
					session: IDS.schedLead,
					who: 'sched-lead'
				})
			]
		}),
		ticket({
			key: 'ENG-144',
			repo: 'scheduler',
			title: 'Pause and resume a job',
			reached: 'pr',
			stages: [stage('branch', at(7)), stage('pr', at(8, 9))],
			branches: [
				branch('sam/eng-144-pause', 'scheduler', {
					pr: 'PR #10 open',
					stages: [stage('branch', at(7)), stage('pr', at(8, 9))]
				})
			],
			commits: [
				commit({
					repo: 'scheduler',
					sha: sha('5'),
					ticket: 'ENG-144',
					at: at(8, 8),
					subject: 'Add pause and resume',
					session: IDS.schedNight,
					who: 'sched-night'
				}),
				commit({
					repo: 'scheduler',
					sha: sha('4'),
					ticket: 'ENG-144',
					at: at(7, 16),
					subject: 'Add the paused flag',
					way: 'none'
				})
			]
		})
	],
	sessions: [
		session({
			id: IDS.schedLead,
			name: 'sched-lead',
			how: 'lead',
			reads_decisions: true,
			commits: 6,
			timing: 1
		}),
		session({
			id: IDS.schedNight,
			name: 'sched-night',
			how: 'took_lead',
			leads: true,
			commits: 2
		})
	],
	unknown_commits: 1,
	repo_credits: [
		credit('scheduler', IDS.schedLead, 'sched-lead', 6, 1, at(6, 15)),
		credit('scheduler', IDS.schedNight, 'sched-night', 2, 0, at(8, 8))
	],
	repo_last: [
		commit({
			repo: 'scheduler',
			sha: sha('5'),
			ticket: 'ENG-144',
			at: at(8, 8),
			subject: 'Add pause and resume',
			session: IDS.schedNight,
			who: 'sched-night'
		})
	],
	parts: [{ repo: 'scheduler', part: 'All four tickets', feeds: [] }]
});

/** ONE_REPO as the record's own sample has it: no lead name, and the session that leads has none */
export const UNNAMED_LEAD: Work = {
	...ONE_REPO,
	lead: '',
	sessions: ONE_REPO.sessions.map((s) => (s.id === IDS.schedNight ? { ...s, name: '' } : s))
};

const olderCommit = (over: Partial<WorkCommit> & Pick<WorkCommit, 'repo' | 'sha' | 'ticket'>) =>
	commit({ way: over.session ? 'timing' : 'none', ...over });

const olderLast = olderCommit({
	repo: 'exporter',
	sha: sha('3'),
	ticket: 'ENG-122',
	at: at(6, 9),
	subject: 'Read rollups in batches',
	session: IDS.reportExporter,
	who: 'eng-120-exporter'
});

/** Today's record: one furthest stop per ticket, no sessions list, every credit by timing */
export const OLDER: Work = work({
	key: 'ENG-120',
	title: 'Counts report',
	lead: 'report-lead',
	lead_session: IDS.reportLead,
	lead_state: 'idle',
	read: 'older',
	tickets: [
		ticket({
			key: 'ENG-121',
			repo: 'collector',
			title: 'Collect the counts',
			reached: 'main',
			stages: [stage('main', at(4, 10), { at_kind: 'latest_commit' })],
			commits: [
				olderCommit({
					repo: 'collector',
					sha: sha('2'),
					ticket: 'ENG-121',
					at: at(4, 10),
					subject: 'Collect the counts',
					session: IDS.reportLead,
					who: 'report-lead'
				}),
				olderCommit({
					repo: 'collector',
					sha: sha('1'),
					ticket: 'ENG-121',
					at: at(3, 10),
					subject: 'Add the counts table',
					session: IDS.reportLead,
					who: 'report-lead'
				})
			]
		}),
		ticket({
			key: 'ENG-122',
			repo: 'exporter',
			title: 'Write the report',
			reached: 'dev',
			stages: [stage('dev', at(6, 9), { at_kind: 'latest_commit' })],
			branches: [
				branch('sam/eng-122-report', 'exporter', {
					stages: [stage('dev', at(6, 9), { at_kind: 'latest_commit' })]
				})
			],
			commits: [
				olderLast,
				olderCommit({
					repo: 'exporter',
					sha: sha('4'),
					ticket: 'ENG-122',
					at: at(5, 9),
					subject: 'Wire the report job'
				})
			]
		}),
		ticket({ key: 'ENG-123', repo: 'exporter', title: 'Email the report', unread: true })
	],
	peers: [peer('exporter', 'eng-120-exporter', IDS.reportExporter, 'idle')],
	unknown_commits: 1,
	repo_credits: [
		credit('collector', IDS.reportLead, 'report-lead', 2, 2, at(4, 10)),
		credit('exporter', IDS.reportExporter, 'eng-120-exporter', 1, 1, at(6, 9))
	],
	repo_last: [
		olderCommit({
			repo: 'collector',
			sha: sha('2'),
			ticket: 'ENG-121',
			at: at(4, 10),
			subject: 'Collect the counts',
			session: IDS.reportLead,
			who: 'report-lead'
		}),
		olderLast
	]
});

const bare = (t: WorkTicket): WorkTicket => ({
	...t,
	unread: false,
	reached: '',
	stages: [],
	kept_branches: [],
	commits: [],
	commit_count: 0,
	branches: t.branches.map((b) => ({ ...b, stages: [] }))
});

/** The same Work when the record could not be read: no stages, commits or credit at all */
export const NOT_READ: Work = {
	...KEPT,
	read: 'none',
	tickets: KEPT.tickets.map(bare),
	tasks: KEPT.tasks.map((t) => ({ ...t, proofs: [] })),
	sessions: [],
	unknown_commits: 0,
	repo_credits: [],
	dropped: [],
	repo_last: [],
	lead_reads_decisions: null
};
