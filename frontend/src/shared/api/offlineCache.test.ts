import { QueryClient } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { forgetCache, persistCache, restoreCache } from './offlineCache';

async function saved(client: QueryClient, userId: string) {
  vi.useFakeTimers();
  const stop = persistCache(client, userId);
  client.setQueryData(['life'], { today: '2026-12-11' });
  await vi.advanceTimersByTimeAsync(2000);
  stop();
  vi.useRealTimers();
}

describe('offline cache', () => {
  afterEach(() => forgetCache());

  it('restores the same user’s data', async () => {
    await saved(new QueryClient(), 'u1');
    const next = new QueryClient();
    restoreCache(next, 'u1');
    expect(next.getQueryData(['life'])).toEqual({ today: '2026-12-11' });
  });

  it('marks restored data stale, so the app asks the server again', async () => {
    await saved(new QueryClient(), 'u1');
    const next = new QueryClient({ defaultOptions: { queries: { staleTime: 30_000 } } });
    restoreCache(next, 'u1');
    expect(next.getQueryCache().find({ queryKey: ['life'] })?.state.isInvalidated).toBe(true);
  });

  it('never shows one user’s data to another and drops it', async () => {
    await saved(new QueryClient(), 'u1');
    const other = new QueryClient();
    restoreCache(other, 'u2');
    expect(other.getQueryData(['life'])).toBeUndefined();
    expect(localStorage.getItem('lifeos.cache.v1')).toBeNull();
  });

  it('survives a corrupt entry', () => {
    localStorage.setItem('lifeos.cache.v1', '{not json');
    const client = new QueryClient();
    expect(() => restoreCache(client, 'u1')).not.toThrow();
    expect(localStorage.getItem('lifeos.cache.v1')).toBeNull();
  });
});
