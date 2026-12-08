import { getContext, setContext } from 'svelte';
import { browser } from '$app/environment';
import type { Work, WorksResponse } from '$lib/api-types';

export const WORKS_CTX = Symbol('works');

export interface WorksCtx {
	/** The latest answer */
	readonly res: WorksResponse | null;
	/** down: the API did not answer */
	readonly status: 'loading' | 'down' | 'ready';
	/** res.source === 'local-agent' */
	readonly joined: boolean;
	/** Closed Works are in res */
	readonly hasClosed: boolean;
	/** Ticks every 15 s, for ages */
	readonly now: number;
	readonly refreshing: boolean;
	/** True after a poll or refresh failed, false again after one is answered */
	readonly stale: boolean;
	/** Asks again with refresh=true, keeping all=true while closed Works are wanted */
	refresh(): Promise<void>;
	/** Asks once with all=true; later polls keep it while closed Works are shown or open */
	loadClosed(): Promise<void>;
	find(key: string): Work | null;
}

export function setWorksCtx(ctx: WorksCtx): void {
	setContext(WORKS_CTX, ctx);
}

export function getWorksCtx(): WorksCtx {
	return getContext<WorksCtx>(WORKS_CTX);
}

let last: WorksResponse | null = null;

/** Kept in the browser only, so nothing is shared between requests on the server */
export function keepAnswer(res: WorksResponse): void {
	if (browser) last = res;
}

/** The answer kept from an earlier visit; null on the server */
export function lastAnswer(): WorksResponse | null {
	return last;
}
