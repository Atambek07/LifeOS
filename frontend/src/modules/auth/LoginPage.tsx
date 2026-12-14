import { zodResolver } from '@hookform/resolvers/zod';
import { ArrowRight, LockKeyhole, Mail } from 'lucide-react';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { ApiError } from '@/shared/api/client';
import { authApi } from '@/shared/api/auth';
import type { AuthResponse, Language } from '@/shared/api/types';
import { Alert, Button, TextField } from '@/shared/components/ui';
import { useErrorMessage } from '@/shared/hooks/useErrorMessage';
import { browserTimezone } from '@/shared/utils/datetime';

import styles from './auth.module.css';
import EmailCodeStep from './EmailCodeStep';
import { GoogleSignIn } from './GoogleSignIn';
import { loginSchema, PASSWORD_MIN, type LoginValues } from './schemas';
import { useCompleteSignIn } from './useCompleteSignIn';

export default function LoginPage() {
  const { t, i18n } = useTranslation('auth');
  const toMessage = useErrorMessage();
  const completeSignIn = useCompleteSignIn();
  const [formError, setFormError] = useState<string | null>(null);
  const [pendingEmail, setPendingEmail] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({ resolver: zodResolver(loginSchema) });

  const signIn = async (call: () => Promise<AuthResponse>) => {
    setFormError(null);
    try {
      completeSignIn(await call());
    } catch (error) {
      setFormError(toMessage(error));
    }
  };

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      completeSignIn(await authApi.login(values));
    } catch (error) {
      // Right password, email not confirmed yet: the server has just sent a code.
      if (error instanceof ApiError && error.code === 'EMAIL_NOT_VERIFIED') {
        setPendingEmail(values.email.trim());
      } else {
        setFormError(toMessage(error));
      }
    }
  });

  const onGoogle = (credential: string) =>
    void signIn(() =>
      authApi.google({
        credential,
        timezone: browserTimezone(),
        language: i18n.language as Language,
      }),
    );

  if (pendingEmail) return <EmailCodeStep email={pendingEmail} />;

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
      <p className={styles.switch}>
        <Link to="/forgot-password">{t('login.forgot')}</Link>
      </p>
      <GoogleSignIn onCredential={onGoogle} />
      <p className={styles.switch}>
        {t('login.noAccount')} <Link to="/register">{t('login.toRegister')}</Link>
      </p>
    </form>
  );
}
