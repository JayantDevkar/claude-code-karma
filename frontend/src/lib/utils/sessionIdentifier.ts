import type { SessionSummary, LiveSessionSummary } from '$lib/api-types';

/**
 * Compute the URL path segment used by SessionCard.svelte when linking to a
 * session detail page. The project-scoped last-opened-highlight on the back-nav
 * route compares against this so it matches the exact card the user clicked.
 *
 * - Chain sessions use a 12-char UUID prefix to disambiguate (bumped from 8:
 *   with 8 hex chars the birthday collision probability is non-trivial across
 *   large session histories; 12 chars brings it to effectively zero).
 * - Non-chain sessions prefer the live slug, then the stored slug,
 *   then fall back to the UUID prefix.
 *
 * GlobalSessionCard.svelte and the live lists use `getSessionPathSegment` below.
 */
export function getSessionUrlIdentifier(
	session: SessionSummary,
	liveSession?: LiveSessionSummary | null
): string {
	const isPartOfChain = session.chain_info !== undefined && session.chain_info !== null;
	if (isPartOfChain) {
		return session.uuid.slice(0, 12);
	}
	const displaySlug = liveSession?.slug ?? session.slug;
	return displaySlug || session.uuid.slice(0, 12);
}

/** The path segment that opens a session: its whole slug, else an id prefix. Never a shortened slug: the API matches it exactly. */
export function getSessionPathSegment(
	uuid: string,
	slug?: string | null,
	liveSlug?: string | null
): string {
	return liveSlug || slug || uuid.slice(0, 12);
}

// Some slugs end in "-of-<the session's own uuid>"; the tail only repeats the id
const OWN_ID_TAIL = /-of-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

/** A slug as shown to people: without a tail that repeats the session id. Links keep the full slug. */
export function displaySlug(slug: string): string {
	return slug.replace(OWN_ID_TAIL, '');
}
