import { QueryClient } from '@tanstack/react-query';

import { ApiError } from '@/shared/api/client';
import { forgetCache, persistCache, restoreCache } from '@/shared/api/offlineCache';
import { useAuthStore } from '@/shared/store/authStore';

export function createQueryClient(): QueryClient {
  const client = new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: false,
        // Do not retry client errors (4xx): they will not succeed on retry.
        retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
      },
      mutations: { retry: false },
    },
  });

  // The store notifies synchronously inside set(), so saved data is in place before the
  // signed-in pages mount and run their queries.
  let stopSaving: (() => void) | undefined;
  useAuthStore.subscribe((now, before) => {
    const id = now.profile?.id;
    if (id && id !== before.profile?.id) {
      restoreCache(client, id);
      stopSaving?.();
      stopSaving = persistCache(client, id);
    }
    if (now.status === 'anonymous' && before.status !== 'anonymous') {
      stopSaving?.();
      stopSaving = undefined;
      client.clear();
      forgetCache();
    }
  });
  return client;
}
