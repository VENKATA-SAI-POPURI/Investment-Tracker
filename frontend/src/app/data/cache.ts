/** The last figures this device saw, so the app opens with numbers at once and freshens them behind. Cleared on sign-out. */
const PREFIX = 'seen:';
/** Entries and the rest behind the first screens: the bulk of it, and the first to go when space runs out. */
export const MORE = '|more';

export function recall<T>(key: string): T | null {
  try { return JSON.parse(localStorage.getItem(PREFIX + key) ?? 'null'); } catch { return null; }
}

const mine = () => Object.keys(localStorage).filter(k => k.startsWith(PREFIX) || k.startsWith('snap:'));

export function remember(key: string, value: unknown) {
  try {
    const text = JSON.stringify(value);
    try { localStorage.setItem(PREFIX + key, text); }
    catch { for (const k of mine()) if (k.endsWith(MORE) || k === PREFIX + key) localStorage.removeItem(k); if (!key.endsWith(MORE)) localStorage.setItem(PREFIX + key, text); }
  } catch { forget(); /* no room at all: start again rather than keep stale copies */ }
}

export function forget() {
  try { for (const k of mine()) localStorage.removeItem(k); } catch { /* storage unavailable */ }
}
