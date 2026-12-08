import { vi } from 'vitest';

export class MemoryStorage {
	private data = new Map<string, string>();

	getItem(key: string): string | null {
		return this.data.get(key) ?? null;
	}

	setItem(key: string, value: string): void {
		this.data.set(key, String(value));
	}

	removeItem(key: string): void {
		this.data.delete(key);
	}

	clear(): void {
		this.data.clear();
	}
}

/** A working localStorage; Node 25 puts a method-less stub in front of jsdom's. Undo with vi.unstubAllGlobals(). */
export function installMemoryStorage(): MemoryStorage {
	const storage = new MemoryStorage();
	vi.stubGlobal('localStorage', storage);
	return storage;
}
