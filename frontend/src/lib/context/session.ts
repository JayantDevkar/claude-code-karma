import { getContext, setContext } from 'svelte';

const SESSION_UUID = Symbol('session-uuid');

/** Lets components deep in a session page (event details) call the session's endpoints */
export function setSessionUuid(get: () => string | null): void {
	setContext(SESSION_UUID, get);
}

/** The session's uuid getter, or one that returns null outside a session page; call during init */
export function useSessionUuid(): () => string | null {
	return getContext<(() => string | null) | undefined>(SESSION_UUID) ?? (() => null);
}
