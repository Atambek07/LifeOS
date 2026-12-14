import { zodResolver } from '@hookform/resolvers/zod';
import { ArrowRight, LockKeyhole, Mail } from 'lucide-react';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useNavigate } from 'react-router';

import { authApi } from '@/shared/api/auth';
import type { AuthResponse, Language } from '@/shared/api/types';
import { Alert, Button, TextField } from '@/shared/components/ui';
import { useErrorMessage } from '@/shared/hooks/useErrorMessage';
import { syncPreferences } from '@/shared/hooks/useSession';
import { useAuthStore } from '@/shared/store/authStore';
import { browserTimezone } from '@/shared/utils/datetime';

import styles from './auth.module.css';
import { GoogleSignIn } from './GoogleSignIn';
import { loginSchema, PASSWORD_MIN, type LoginValues } from './schemas';

export default function LoginPage() {
  const { t, i18n } = useTranslation('auth');
  const toMessage = useErrorMessage();
  const navigate = useNavigate();
  const location = useLocation();
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({ resolver: zodResolver(loginSchema) });

  const signIn = async (call: () => Promise<AuthResponse>) => {
    setFormError(null);
    try {
      const { access, profile } = await call();
      useAuthStore.getState().setSession(access, profile);
      syncPreferences(profile);
      const from = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname;
      navigate(from && from !== '/login' ? from : '/', { replace: true });
    } catch (error) {
      setFormError(toMessage(error));
    }
  };

  const onSubmit = handleSubmit((values) => signIn(() => authApi.login(values)));

  const onGoogle = (credential: string) =>
    void signIn(() =>
      authApi.google({
        credential,
        timezone: browserTimezone(),
        language: i18n.language as Language,
      }),
    );

  return (
    <form className={styles.form} onSubmit={onSubmit} noValidate>
      <div className={styles.heading}>
        <h1>{t('login.title')}</h1>
        <p>{t('login.subtitle')}</p>
      </div>
      {formError ? <Alert>{formError}</Alert> : null}
      <TextField
        label={t('fields.email')}
        type="email"
        autoComplete="email"
        autoFocus
        placeholder="you@example.com"
        icon={<Mail size={16} />}
        error={errors.email?.message && t(errors.email.message)}
        {...register('email')}
      />
      <TextField
        label={t('fields.password')}
        type="password"
        autoComplete="current-password"
        icon={<LockKeyhole size={16} />}
        error={errors.password?.message && t(errors.password.message, { count: PASSWORD_MIN })}
        {...register('password')}
      />
      <Button
        type="submit"
        size="lg"
        block
        loading={isSubmitting}
        icon={isSubmitting ? undefined : <ArrowRight size={17} />}
        className={styles.submit}
      >
        {t('login.submit')}
      </Button>
      <GoogleSignIn onCredential={onGoogle} />
      <p className={styles.switch}>
        {t('login.noAccount')} <Link to="/register">{t('login.toRegister')}</Link>
      </p>
    </form>
  );
}
