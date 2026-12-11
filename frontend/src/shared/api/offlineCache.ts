/**
 * Keeps the last loaded data on the device, so a reopened app shows it at once and refreshes
 * in the background (the server is a quarter-second away). Tied to the signed-in user and
 * wiped on sign-out. Tokens are never stored here (ADR-004): only API data.
 */
import { dehydrate, hydrate, type QueryClient } from '@tanstack/react-query';

const KEY = 'lifeos.cache.v1';
const MAX_AGE_MS = 7 * 24 * 3600_000;
const SAVE_DELAY_MS = 1500;

interface Saved {
  userId: string;
  savedAt: number;
  state: unknown;
}

/** Load the saved data for this user into the client; nothing when another user saved it. */
export function restoreCache(client: QueryClient, userId: string): void {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return;
    const saved = JSON.parse(raw) as Saved;
    if (saved.userId !== userId || Date.now() - saved.savedAt > MAX_AGE_MS) {
      forgetCache();
      return;
    }
    hydrate(client, saved.state as Parameters<typeof hydrate>[1]);
    // Saved data may be older than it looks (saving lags behind changes, other devices write
    // too): show it, but let every screen ask the server again when it mounts.
    void client.invalidateQueries({ refetchType: 'none' });
  } catch {
    forgetCache(); // a corrupt entry must not block the app
  }
}

/** Save successful queries a moment after they change. Returns the unsubscribe function. */
export function persistCache(client: QueryClient, userId: string): () => void {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const save = () => {
    try {
      const state = dehydrate(client, {
        shouldDehydrateQuery: (q) => q.state.status === 'success',
      });
      localStorage.setItem(KEY, JSON.stringify({ userId, savedAt: Date.now(), state }));
    } catch {
      // shortcut: a full localStorage just skips saving; the app still works online
    }
  };
  const unsubscribe = client.getQueryCache().subscribe((event) => {
    if (event.type !== 'updated') return;
    clearTimeout(timer);
    timer = setTimeout(save, SAVE_DELAY_MS);
  });
  return () => {
    clearTimeout(timer);
    unsubscribe();
  };
}

export function forgetCache(): void {
  try {
    localStorage.removeItem(KEY);
  } catch {
    // storage unavailable (private mode): nothing was saved either
  }
}
