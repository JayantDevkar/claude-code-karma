import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { PERMISSION_MODE_OPTIONS, type ClaudeSettings } from '$lib/api-types';
import {
	SETTINGS_MANIFEST,
	attributionOverridesToggle,
	permissionModeChoice
} from '$lib/settings-manifest';
import SettingsPage from '../routes/settings/+page.svelte';
import vendored from '../../../schema/claude-code-settings.schema.json';

type Schema = { enum: string[]; properties: Record<string, Schema> };
const schema = vendored as unknown as Schema;

describe('settings page options against the vendored schema', () => {
	for (const entry of SETTINGS_MANIFEST.filter((e) => e.type === 'enum')) {
		it(`${entry.key} offers exactly the schema's values`, () => {
			const offered = entry.options!.map((o) => o.value).sort();
			expect(offered).toEqual([...schema.properties[entry.key].enum].sort());
		});
	}

	it('offers every permission mode but the alias and the undocumented one', () => {
		const modes = schema.properties.permissions.properties.defaultMode.enum;
		expect(PERMISSION_MODE_OPTIONS.map((o) => o.value).sort()).toEqual(
			modes.filter((m) => m !== 'manual' && m !== 'delegate').sort()
		);
	});
});

describe('permissionModeChoice', () => {
	it('separates "not set" from the explicit manual mode', () => {
		expect(permissionModeChoice(undefined).value).toBe('');
		expect(permissionModeChoice('default').value).toBe('default');
		expect(permissionModeChoice('manual').value).toBe('default');
	});

	it('shows a mode it does not know instead of another one', () => {
		const choice = permissionModeChoice('someFutureMode');
		expect(choice.value).toBe('someFutureMode');
		expect(choice.options.some((o) => o.value === 'someFutureMode')).toBe(true);
	});
});

describe('attributionOverridesToggle', () => {
	it.each([
		[{}, false],
		[{ attribution: { sessionUrl: false } }, false],
		[{ attribution: { commit: '' } }, true],
		[{ attribution: { pr: 'x' } }, true],
		[{ attribution: false as const }, true],
		[{ attribution: null }, false]
	])('%j -> %s', (settings, expected) => {
		expect(attributionOverridesToggle(settings as ClaudeSettings)).toBe(expected);
	});
});

describe('settings page', () => {
	let puts: unknown[];
	let putHeaders: HeadersInit | undefined;

	function serve(settings: Record<string, unknown>) {
		puts = [];
		vi.stubGlobal(
			'fetch',
			vi.fn(async (url: string, init?: RequestInit) => {
				if (init?.method === 'PUT') {
					puts.push(JSON.parse(String(init.body)));
					putHeaders = init.headers;
				}
				const body = String(url).endsWith('/environment')
					? { spellcheckers: [], settingsPath: '' }
					: settings;
				return new Response(JSON.stringify(body), { status: 200 });
			})
		);
	}

	async function open(section: string) {
		render(SettingsPage);
		await fireEvent.click(await screen.findByRole('button', { name: new RegExp(section) }));
	}

	// jsdom has no Web Animations, which the sections' slide transition needs.
	beforeEach(() => {
		Element.prototype.animate = vi.fn(
			() => ({ cancel() {}, finished: Promise.resolve() }) as unknown as Animation
		);
	});
	afterEach(() => {
		cleanup();
		vi.unstubAllGlobals();
		delete (Element.prototype as Partial<Element>).animate;
	});

	it('shows extended thinking as on when it is not set', async () => {
		serve({});
		await open('General');
		const toggle = await screen.findByRole('switch', { name: 'Extended Thinking' });
		expect(toggle.getAttribute('aria-checked')).toBe('true');
		await fireEvent.click(toggle);
		await waitFor(() => expect(puts).toEqual([{ alwaysThinkingEnabled: false }]));
	});

	it('marks a save as coming from the dashboard', async () => {
		serve({});
		await open('General');
		await fireEvent.click(await screen.findByRole('switch', { name: 'Extended Thinking' }));
		await waitFor(() => expect(puts).toHaveLength(1));
		expect(new Headers(putHeaders).get('X-Karma-Dashboard')).toBe('1');
	});

	it('sends only the changed permission field', async () => {
		serve({ permissions: { defaultMode: 'auto', futureKey: true, allow: ['Read'] } });
		await open('Permissions');
		const select = await screen.findByDisplayValue('Auto');
		await fireEvent.change(select, { target: { value: 'plan' } });
		await waitFor(() => expect(puts).toEqual([{ permissions: { defaultMode: 'plan' } }]));
	});

	it('deletes the mode when "Claude Code default" is picked', async () => {
		serve({ permissions: { defaultMode: 'plan' } });
		await open('Permissions');
		const select = await screen.findByDisplayValue('Plan Mode');
		await fireEvent.change(select, { target: { value: '' } });
		await waitFor(() => expect(puts).toEqual([{ permissions: { defaultMode: null } }]));
	});

	it('disables the attribution switch when `attribution` overrides it', async () => {
		serve({ attribution: { commit: '' } });
		await open('Git');
		const toggle = await screen.findByRole('switch', { name: 'Commit Attribution' });
		expect((toggle as HTMLButtonElement).disabled).toBe(true);
	});
});
