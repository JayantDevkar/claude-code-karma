import { describe, it, expect } from 'vitest';
import { formatTimeRange } from '$lib/utils';

describe('formatTimeRange', () => {
	const at = (month: number, day: number, h: number, m: number) =>
		new Date(new Date().getFullYear(), month, day, h, m).toISOString();

	it('gives the end time alone when the span stays within one day', () => {
		expect(formatTimeRange(at(10, 23, 11, 8), at(10, 23, 11, 29))).toBe(
			'Nov 23, 11:08 AM → 11:29 AM'
		);
	});

	it('gives both dates when the span crosses a day', () => {
		expect(formatTimeRange(at(8, 30, 10, 50), at(9, 8, 17, 10))).toBe(
			'Sep 30, 10:50 AM → Oct 8, 5:10 PM'
		);
	});

	it('gives only the start when there is no end', () => {
		expect(formatTimeRange(at(10, 23, 11, 8))).toBe('Nov 23, 11:08 AM');
	});
});
