import type { WorksResponse } from '$lib/api-types';
import { API_BASE } from '$lib/config';
import { fetchWithFallback } from '$lib/utils/api-fetch';

export async function load({ fetch, url }) {
	const showClosed = url.searchParams.get('closed') === '1';
	// local-agent takes seconds when its cache is cold, so the page renders first and the Works stream in
	const works = fetchWithFallback<WorksResponse | null>(
		fetch,
		`${API_BASE}/works${showClosed ? '?all=true' : ''}`,
		null
	);
	return { works, showClosed };
}
