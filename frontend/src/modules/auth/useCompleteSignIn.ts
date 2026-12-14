import { useCallback } from 'react';
import { useLocation, useNavigate } from 'react-router';

import type { AuthResponse } from '@/shared/api/types';
import { syncPreferences } from '@/shared/hooks/useSession';
import { useAuthStore } from '@/shared/store/authStore';

/** Stores the session and returns to the page that asked for sign-in (or home). */
export function useCompleteSignIn() {
  const navigate = useNavigate();
  const location = useLocation();
  return useCallback(
    ({ access, profile }: AuthResponse) => {
      useAuthStore.getState().setSession(access, profile);
      syncPreferences(profile);
      const from = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname;
      navigate(from && !['/login', '/register'].includes(from) ? from : '/', { replace: true });
    },
    [location.state, navigate],
  );
}
