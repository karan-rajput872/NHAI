import { useEffect, useRef, useState } from 'react';

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: {
          initialize: (config: {
            client_id: string;
            callback: (response: { credential?: string }) => void;
          }) => void;
          renderButton: (
            parent: HTMLElement,
            options: {
              theme?: 'outline' | 'filled_blue' | 'filled_black';
              size?: 'large' | 'medium' | 'small';
              text?: 'signin_with' | 'signup_with' | 'continue_with';
              width?: number;
            },
          ) => void;
        };
      };
    };
  }
}

interface GoogleSignInButtonProps {
  onCredential: (idToken: string) => void | Promise<void>;
  onError?: (message: string) => void;
  text?: 'signin_with' | 'signup_with' | 'continue_with';
  disabled?: boolean;
}

const GOOGLE_CLIENT_ID = (
  (import.meta as ImportMeta & { env?: Record<string, string | undefined> }).env
    ?.VITE_GOOGLE_CLIENT_ID ?? ''
).trim();

export function GoogleSignInButton({
  onCredential,
  onError,
  text = 'continue_with',
  disabled = false,
}: GoogleSignInButtonProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [scriptError, setScriptError] = useState<string | null>(null);

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID || disabled) return;

    let cancelled = false;
    const renderGoogleButton = () => {
      if (cancelled || !containerRef.current || !window.google?.accounts?.id) {
        return;
      }
      containerRef.current.innerHTML = '';
      window.google.accounts.id.initialize({
        client_id: GOOGLE_CLIENT_ID,
        callback: (response) => {
          if (response?.credential) {
            void onCredential(response.credential);
          } else {
            onError?.('Google authentication was cancelled or returned no credential.');
          }
        },
      });
      window.google.accounts.id.renderButton(containerRef.current, {
        theme: 'outline',
        size: 'large',
        text,
        width: 360,
      });
    };

    if (window.google?.accounts?.id) {
      renderGoogleButton();
      return () => {
        cancelled = true;
      };
    }

    const existingScript = document.querySelector<HTMLScriptElement>(
      'script[src="https://accounts.google.com/gsi/client"]',
    );
    if (existingScript) {
      existingScript.addEventListener('load', renderGoogleButton);
      return () => {
        cancelled = true;
        existingScript.removeEventListener('load', renderGoogleButton);
      };
    }

    const script = document.createElement('script');
    script.src = 'https://accounts.google.com/gsi/client';
    script.async = true;
    script.defer = true;
    script.onload = renderGoogleButton;
    script.onerror = () => {
      if (!cancelled) {
        setScriptError('Unable to load Google Sign-In script.');
      }
    };
    document.head.appendChild(script);

    return () => {
      cancelled = true;
    };
  }, [disabled, onCredential, onError, text]);

  if (!GOOGLE_CLIENT_ID) {
    return (
      <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-center text-xs text-slate-600">
        Google Sign-In requires <code className="font-mono">VITE_GOOGLE_CLIENT_ID</code> to be configured.
      </div>
    );
  }

  if (scriptError) {
    return (
      <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-center text-xs text-amber-800">
        {scriptError}
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className={`flex min-h-[40px] justify-center ${disabled ? 'pointer-events-none opacity-60' : ''}`}
    />
  );
}
