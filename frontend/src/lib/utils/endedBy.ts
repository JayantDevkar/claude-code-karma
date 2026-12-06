import { formatDate } from '$lib/utils';

import type { EndedBy } from '$lib/api-types';

export type { EndedBy };
export type EndedByTone = 'warning' | 'error' | 'muted';

export interface EndedByInfo {
	label: string;
	tone: EndedByTone;
	tooltip: string;
}

// Label, tone and tooltip for how a session or subagent ended; null when nothing notable.
export function endedByLabel(
	endedBy: EndedBy | null | undefined,
	resetsAt: string | null | undefined,
	now: Date
): EndedByInfo | null {
	switch (endedBy) {
		case 'limit': {
			const reset = resetsAt ? new Date(resetsAt) : null;
			const future = reset !== null && !isNaN(reset.getTime()) && reset.getTime() > now.getTime();
			const label = future ? `Stopped by limit · resets ${formatDate(resetsAt as string)}` : 'Stopped by limit';
			return {
				label,
				tone: 'warning',
				tooltip: 'The last turn was cut off by a usage limit.'
			};
		}
		case 'refusal':
			return {
				label: 'Refused',
				tone: 'error',
				tooltip: 'The last turn ended with a refusal from the model.'
			};
		case 'api_error':
			return {
				label: 'Ended on API error',
				tone: 'muted',
				tooltip: 'The last turn ended with an API error.'
			};
		default:
			return null;
	}
}

export interface EndingBanner {
	headline: string;
	/** The reset time for a limit, else the first line of what the failing turn said */
	detail: string | null;
	tone: 'warning' | 'error';
}

// The banner under a session's title when its last turn failed; null when it ended normally.
export function endingBanner(
	endedBy: EndedBy | null | undefined,
	resetsAt: string | null | undefined,
	endedAt: string | null | undefined,
	message: string | null | undefined,
	now: Date
): EndingBanner | null {
	const when = endedAt ? ` at ${formatDate(endedAt)}` : '';
	switch (endedBy) {
		case 'limit': {
			const reset = resetsAt ? new Date(resetsAt) : null;
			const future = reset !== null && !isNaN(reset.getTime()) && reset > now;
			return {
				headline: `Stopped by the usage limit${when}`,
				detail: future ? `Resets ${formatDate(resetsAt as string)}` : (message ?? null),
				tone: 'warning'
			};
		}
		case 'refusal':
			return {
				headline: `Ended on a refusal${when}`,
				detail: message ?? null,
				tone: 'error'
			};
		case 'api_error':
			return {
				headline: `Ended on an API error${when}`,
				detail: message ?? null,
				tone: 'error'
			};
		default:
			return null;
	}
}
