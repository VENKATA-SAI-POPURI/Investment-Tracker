/** The last figures this device saw, so the app opens with numbers at once and freshens them behind. Cleared on sign-out. */
const PREFIX = 'seen:';

export function recall<T>(key: string): T | null {
  try { return JSON.parse(localStorage.getItem(PREFIX + key) ?? 'null'); } catch { return null; }
}

export function remember(key: string, value: unknown) {
  try { localStorage.setItem(PREFIX + key, JSON.stringify(value)); } catch { forget(); /* full: start again rather than keep stale copies */ }
}

export function forget() {
  try { for (const k of Object.keys(localStorage)) if (k.startsWith(PREFIX) || k.startsWith('snap:')) localStorage.removeItem(k); } catch { /* storage unavailable */ }
}
