import { FormEvent, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Eye, EyeOff, ShieldCheck } from 'lucide-react';
import { GoogleSignInButton } from '../components/auth/GoogleSignInButton';
import { Button } from '../components/ui/Button';
import { useDprSession } from '../context/DprSessionContext';
import {
  loginWithCredentials,
  loginWithGoogleCredential,
} from '../services/authService';

export function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const {
    refreshCurrentUser,
    startGuestSession,
    authError,
    clearAuthError,
    isAuthLoading,
  } = useDprSession();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const rawFrom = (location.state as { from?: string } | null)?.from;
  const redirectTarget =
    typeof rawFrom === 'string' &&
    rawFrom.startsWith('/') &&
    rawFrom !== '/login' &&
    rawFrom !== '/register'
      ? rawFrom
      : '/dashboard';

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    clearAuthError();
    setSubmitting(true);
    try {
      await loginWithCredentials(email.trim(), password, rememberMe);
      await refreshCurrentUser();
      navigate(redirectTarget, { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to sign in.');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleGoogleCredential(idToken: string) {
    setError(null);
    clearAuthError();
    setSubmitting(true);
    try {
      await loginWithGoogleCredential(idToken, rememberMe);
      await refreshCurrentUser();
      navigate(redirectTarget, { replace: true });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Google sign-in failed.',
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleGuestContinue() {
    setError(null);
    clearAuthError();
    const ok = await startGuestSession();
    if (ok) {
      navigate(redirectTarget, { replace: true });
    }
  }

  const displayError = error || authError;

  return (
    <div className="mx-auto mt-8 max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="mb-5 flex items-center gap-2.5">
        <ShieldCheck className="h-6 w-6 text-blue-600" aria-hidden="true" />
        <div>
          <h1 className="text-lg font-semibold text-slate-900">
            Sign in to DPR SENTRY
          </h1>
          <p className="text-xs text-slate-500">
            Access your NHAI DPR projects, validations, and appraisal reports
          </p>
        </div>
      </div>

      {displayError && (
        <div
          role="alert"
          className="mb-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {displayError}
        </div>
      )}

      <div className="mb-4">
        <GoogleSignInButton
          text="continue_with"
          disabled={submitting || isAuthLoading}
          onCredential={handleGoogleCredential}
          onError={(msg) => setError(msg)}
        />
      </div>

      <div className="relative my-4 flex items-center">
        <div className="flex-grow border-t border-slate-200" />
        <span className="mx-3 text-[11px] font-medium uppercase tracking-wider text-slate-400">
          or sign in with email
        </span>
        <div className="flex-grow border-t border-slate-200" />
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label
            htmlFor="login-email"
            className="mb-1 block text-xs font-medium text-slate-700"
          >
            Email address
          </label>
          <input
            id="login-email"
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
            placeholder="engineer@nhai.gov.in"
          />
        </div>

        <div>
          <div className="mb-1 flex items-center justify-between">
            <label
              htmlFor="login-password"
              className="block text-xs font-medium text-slate-700"
            >
              Password
            </label>
            <Link
              to="/forgot-password"
              className="text-xs font-medium text-blue-600 hover:underline"
            >
              Forgot password?
            </Link>
          </div>
          <div className="relative">
            <input
              id="login-password"
              type={showPassword ? 'text' : 'password'}
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 pr-10 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
            />
            <button
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              className="absolute inset-y-0 right-0 flex items-center px-3 text-slate-500 hover:text-slate-800"
            >
              {showPassword ? (
                <EyeOff className="h-4 w-4" />
              ) : (
                <Eye className="h-4 w-4" />
              )}
            </button>
          </div>
        </div>

        <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-700">
          <input
            type="checkbox"
            checked={rememberMe}
            onChange={(e) => setRememberMe(e.target.checked)}
            className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
          />
          <span>Remember me on this device</span>
        </label>

        <Button
          type="submit"
          variant="primary"
          loading={submitting}
          disabled={submitting || isAuthLoading}
          className="w-full"
        >
          {submitting ? 'Signing in...' : 'Sign In'}
        </Button>
      </form>

      <p className="mt-4 text-center text-xs text-slate-600">
        New to DPR SENTRY?{' '}
        <Link
          to="/register"
          className="font-medium text-blue-600 hover:underline"
        >
          Create Account
        </Link>
      </p>

      <div className="mt-5 border-t border-slate-200 pt-4">
        <p className="mb-2 text-xs text-slate-500">
          Prefer a temporary isolated sandbox without registering?
        </p>
        <Button
          type="button"
          variant="secondary"
          disabled={submitting || isAuthLoading}
          onClick={() => void handleGuestContinue()}
          className="w-full"
        >
          Continue with Guest Workspace
        </Button>
      </div>
    </div>
  );
}
