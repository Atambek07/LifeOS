import { api, request } from '@/shared/api/client';
import type { AuthResponse, Language, Profile } from '@/shared/api/types';

export interface RegisterInput {
  email: string;
  password: string;
  display_name: string;
  timezone: string;
  language: Language;
}

/** Sign-up only sends a code; /auth/email/verify/ activates the account and signs in. */
export interface SignupResult {
  verification_required: true;
  email: string;
}

export interface PasswordResetInput {
  email: string;
  code: string;
  new_password: string;
}

export interface GoogleSignInInput {
  credential: string;
  timezone: string;
  language: Language;
}

export interface LoginInput {
  email: string;
  password: string;
}

export const authApi = {
  register: (input: RegisterInput) =>
    request<SignupResult>('/auth/register/', {
      method: 'POST',
      body: input,
      skipAuthRefresh: true,
    }),
  login: (input: LoginInput) =>
    request<AuthResponse>('/auth/login/', { method: 'POST', body: input, skipAuthRefresh: true }),
  verifyEmail: (email: string, code: string) =>
    request<AuthResponse>('/auth/email/verify/', {
      method: 'POST',
      body: { email, code },
      skipAuthRefresh: true,
    }),
  resendCode: (email: string) =>
    request<void>('/auth/email/resend/', {
      method: 'POST',
      body: { email },
      skipAuthRefresh: true,
    }),
  requestPasswordReset: (email: string) =>
    request<void>('/auth/password/reset/', {
      method: 'POST',
      body: { email },
      skipAuthRefresh: true,
    }),
  confirmPasswordReset: (input: PasswordResetInput) =>
    request<AuthResponse>('/auth/password/reset/confirm/', {
      method: 'POST',
      body: input,
      skipAuthRefresh: true,
    }),
  googleConfig: () => request<{ client_id: string }>('/auth/google/', { skipAuthRefresh: true }),
  google: (input: GoogleSignInInput) =>
    request<AuthResponse>('/auth/google/', { method: 'POST', body: input, skipAuthRefresh: true }),
  logout: () =>
    request<void>('/auth/logout/', {
      method: 'POST',
      csrf: true,
      skipAuthRefresh: true,
      idempotencyKey: false,
    }),
  changePassword: (old_password: string, new_password: string) =>
    api.post<{ access: string }>('/auth/password/change/', { old_password, new_password }),
};

export const profileApi = {
  get: () => api.get<Profile>('/profile/'),
  update: (patch: Partial<Profile>) => api.patch<Profile>('/profile/', patch),
  completeOnboarding: () => api.post<Profile>('/profile/onboarding/complete/'),
};
