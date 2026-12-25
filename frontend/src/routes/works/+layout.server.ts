import type { WorksResponse } from '$lib/api-types';
import { API_BASE } from '$lib/config';
import { fetchWithFallback } from '$lib/utils/api-fetch';

export async function load({ fetch }) {
	// Open Works only: all=true runs gh pr list for every closed Work's repos and can outlast the API's 45 s limit
	const works = fetchWithFallback<WorksResponse | null>(fetch, `${API_BASE}/works`, null);
	return { works };
}
