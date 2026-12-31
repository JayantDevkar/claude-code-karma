/**
 * Centralized configuration for Claude Code Karma frontend.
 *
 * API Base URL:
 * - Always http://localhost:8020
 * - PUBLIC_API_URL has no effect: Vite does not expose it to import.meta.env
 */

/**
 * API base URL for all backend requests.
 * @example
 * ```ts
 * import { API_BASE } from '$lib/config';
 * const response = await fetch(`${API_BASE}/projects`);
 * ```
 */
export const API_BASE = import.meta.env.PUBLIC_API_URL || 'http://localhost:8020';

/**
 * API request timeout in milliseconds (default: 30 seconds)
 */
export const API_TIMEOUT = 30_000;

/**
 * Polling intervals for real-time data
 */
export const POLLING_INTERVALS = {
	/** Live sessions polling interval (ms) */
	LIVE_SESSIONS: 2_000,
	/** Historical data polling interval (ms) */
	HISTORICAL_DATA: 30_000
} as const;
