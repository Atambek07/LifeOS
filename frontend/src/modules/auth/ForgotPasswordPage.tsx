import { ArrowRight, LockKeyhole, Mail } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { ApiError } from '@/shared/api/client';
import { authApi } from '@/shared/api/auth';
import { Alert, Button, TextField } from '@/shared/components/ui';
import { useErrorMessage } from '@/shared/hooks/useErrorMessage';

import styles from './auth.module.css';
import { CODE_PATTERN, CodeField, ResendButton } from './EmailCodeStep';
import { PASSWORD_MIN } from './schemas';
import { useCompleteSignIn } from './useCompleteSignIn';

const EMAIL_PATTERN = /^\S+@\S+\.\S+$/;

/** Forgotten password: email → code from the email + new password → signed in. */
export default function ForgotPasswordPage() {
  const { t } = useTranslation('auth');
  const toMessage = useErrorMessage();
  const completeSignIn = useCompleteSignIn();
  const [step, setStep] = useState<'email' | 'code'>('email');
  const [email, setEmail] = useState('');
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const requestCode = async (event: FormEvent) => {
    event.preventDefault();
    if (!EMAIL_PATTERN.test(email.trim())) {
      setError(t('validation.emailInvalid'));
      return;
    }
    setError(null);
    setBusy(true);
    try {
      await authApi.requestPasswordReset(email.trim());
      setStep('code');
    } catch (err) {
      setError(toMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const reset = async (event: FormEvent) => {
    event.preventDefault();
    if (!CODE_PATTERN.test(code)) {
      setError(t('code.sixDigits'));
      return;
    }
    if (password.length < PASSWORD_MIN) {
      setError(t('validation.passwordMin', { count: PASSWORD_MIN }));
      return;
    }
    setError(null);
    setBusy(true);
    try {
      completeSignIn(
        await authApi.confirmPasswordReset({ email: email.trim(), code, new_password: password }),
      );
    } catch (err) {
      const field = err instanceof ApiError ? err.fieldErrors().new_password : undefined;
      setError(field ?? toMessage(err));
      setBusy(false);
    }
  };

  return step === 'email' ? (
    <form className={styles.form} onSubmit={requestCode} noValidate>
      <div className={styles.heading}>
        <h1>{t('forgot.title')}</h1>
        <p>{t('forgot.subtitle')}</p>
      </div>
      {error ? <Alert>{error}</Alert> : null}
      <TextField
        label={t('fields.email')}
        type="email"
        autoComplete="email"
        autoFocus
        placeholder="you@example.com"
        icon={<Mail size={16} />}
        value={email}
        onChange={(e) => setEmail(e.target.value)}
      />
      <Button
        type="submit"
        size="lg"
        block
        loading={busy}
        icon={busy ? undefined : <ArrowRight size={17} />}
        className={styles.submit}
      >
        {t('forgot.sendCode')}
      </Button>
      <p className={styles.switch}>
        <Link to="/login">{t('forgot.backToLogin')}</Link>
      </p>
    </form>
  ) : (
    <form className={styles.form} onSubmit={reset} noValidate>
      <div className={styles.heading}>
        <h1>{t('forgot.title')}</h1>
        <p>{t('forgot.sent', { email: email.trim() })}</p>
      </div>
      {error ? <Alert>{error}</Alert> : null}
      <CodeField value={code} onChange={setCode} />
      <TextField
        label={t('fields.newPassword')}
        type="password"
        autoComplete="new-password"
        icon={<LockKeyhole size={16} />}
        hint={t('validation.passwordMin', { count: PASSWORD_MIN })}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
      />
      <Button type="submit" size="lg" block loading={busy} className={styles.submit}>
        {t('forgot.submit')}
      </Button>
      <ResendButton
        onResend={() => authApi.requestPasswordReset(email.trim())}
        onError={(err) => setError(toMessage(err))}
      />
    </form>
  );
}
