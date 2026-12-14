import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { authApi } from '@/shared/api/auth';

import styles from './auth.module.css';

interface GoogleIdentity {
  initialize(options: {
    client_id: string;
    callback: (response: { credential: string }) => void;
  }): void;
  renderButton(parent: HTMLElement, options: Record<string, unknown>): void;
}

declare global {
  interface Window {
    google?: { accounts: { id: GoogleIdentity } };
  }
}

const GSI_SCRIPT = 'https://accounts.google.com/gsi/client';

function loadGoogleScript(): Promise<void> {
  if (window.google) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = GSI_SCRIPT;
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error('Google Identity script failed to load'));
    document.head.append(script);
  });
}

/** "Continue with Google" button; renders nothing until the server reports a client id. */
export function GoogleSignIn({ onCredential }: { onCredential: (credential: string) => void }) {
  const { i18n } = useTranslation();
  const container = useRef<HTMLDivElement>(null);
  const handler = useRef(onCredential);
  const [clientId, setClientId] = useState('');

  useEffect(() => {
    handler.current = onCredential;
  }, [onCredential]);

  useEffect(() => {
    let cancelled = false;
    authApi
      .googleConfig()
      .then((config) => {
        if (!cancelled) setClientId(config.client_id);
      })
      // Password sign-in still works; the button just stays hidden.
      .catch((error: unknown) => console.warn('Google sign-in unavailable', error));
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!clientId) return;
    let cancelled = false;
    loadGoogleScript()
      .then(() => {
        const el = container.current;
        if (cancelled || !el || !window.google) return;
        window.google.accounts.id.initialize({
          client_id: clientId,
          callback: (response) => handler.current(response.credential),
        });
        window.google.accounts.id.renderButton(el, {
          theme: 'outline',
          size: 'large',
          text: 'continue_with',
          locale: i18n.language,
          width: Math.min(el.offsetWidth || 320, 400), // Google caps the button at 400px
        });
      })
      .catch((error: unknown) => console.warn('Google sign-in unavailable', error));
    return () => {
      cancelled = true;
    };
  }, [clientId, i18n.language]);

  if (!clientId) return null;
  return <div ref={container} className={styles.google} />;
}
