import { FormEvent, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Eye, EyeOff, ShieldCheck } from 'lucide-react';
import { GoogleSignInButton } from '../components/auth/GoogleSignInButton';
import { Button } from '../components/ui/Button';
import { useDprSession } from '../context/DprSessionContext';
import {
  loginWithGoogleCredential,
  registerWithCredentials,
} from '../services/authService';

function getPasswordStrengthLabel(pw: string): {
  label: string;
  toneClass: string;
} {
  if (!pw) return { label: 'At least 8 characters', toneClass: 'text-slate-500' };
  if (pw.length < 8) return { label: 'Too short (min 8 characters)', toneClass: 'text-red-600' };
  if (pw.length >= 12) return { label: 'Strong password', toneClass: 'text-emerald-700' };
  return { label: 'Acceptable length', toneClass: 'text-amber-700' };
}

export function RegisterPage() {
  const navigate = useNavigate();
  const { refreshCurrentUser, clearAuthError, isAuthLoading } = useDprSession();

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [acceptTerms, setAcceptTerms] = useState(true);
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const strength = getPasswordStrengthLabel(password);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    clearAuthError();

    if (fullName.trim().length < 2) {
      setError('Please enter your full name.');
      return;
    }
    if (password.length < 8) {
      setError('Your password must be at least 8 characters long.');
      return;
    }
    if (password !== confirmPassword) {
      setError('The passwords do not match.');
      return;
    }
    if (!acceptTerms) {
      setError('Please accept the Terms and Privacy Policy to continue.');
      return;
    }

    setSubmitting(true);
    try {
      await registerWithCredentials({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        confirm_password: confirmPassword,
        accept_terms: acceptTerms,
      });
      await refreshCurrentUser();
      navigate('/dashboard', { replace: true });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Unable to create account.',
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleGoogleCredential(idToken: string) {
    setError(null);
    clearAuthError();
    setSubmitting(true);
    try {
      await loginWithGoogleCredential(idToken, true);
      await refreshCurrentUser();
      navigate('/dashboard', { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Google sign-up failed.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto mt-8 max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="mb-5 flex items-center gap-2.5">
        <ShieldCheck className="h-6 w-6 text-blue-600" aria-hidden="true" />
        <div>
          <h1 className="text-lg font-semibold text-slate-900">
            Create DPR SENTRY Account
          </h1>
          <p className="text-xs text-slate-500">
            Save DPR projects, reviews, and exports to your personal workspace
          </p>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="mb-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      <div className="mb-4">
        <GoogleSignInButton
          text="signup_with"
          disabled={submitting || isAuthLoading}
          onCredential={handleGoogleCredential}
          onError={(msg) => setError(msg)}
        />
      </div>

      <div className="relative my-4 flex items-center">
        <div className="flex-grow border-t border-slate-200" />
        <span className="mx-3 text-[11px] font-medium uppercase tracking-wider text-slate-400">
          or register with email
        </span>
        <div className="flex-grow border-t border-slate-200" />
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label
            htmlFor="register-name"
            className="mb-1 block text-xs font-medium text-slate-700"
          >
            Full name
          </label>
          <input
            id="register-name"
            type="text"
            required
            autoComplete="name"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
            placeholder="A. K. Sharma"
          />
        </div>

        <div>
          <label
            htmlFor="register-email"
            className="mb-1 block text-xs font-medium text-slate-700"
          >
            Email address
          </label>
          <input
            id="register-email"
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
          <label
            htmlFor="register-password"
            className="mb-1 block text-xs font-medium text-slate-700"
          >
            Password
          </label>
          <div className="relative">
            <input
              id="register-password"
              type={showPassword ? 'text' : 'password'}
              required
              minLength={8}
              autoComplete="new-password"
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
          <p className={`mt-1 text-[11px] ${strength.toneClass}`}>
            {strength.label}
          </p>
        </div>

        <div>
          <label
            htmlFor="register-confirm"
            className="mb-1 block text-xs font-medium text-slate-700"
          >
            Confirm password
          </label>
          <input
            id="register-confirm"
            type={showPassword ? 'text' : 'password'}
            required
            minLength={8}
            autoComplete="new-password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
          />
        </div>

        <label className="flex cursor-pointer items-start gap-2 text-xs text-slate-700">
          <input
            type="checkbox"
            checked={acceptTerms}
            onChange={(e) => setAcceptTerms(e.target.checked)}
            className="mt-0.5 h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
          />
          <span>
            I accept the DPR SENTRY Terms of Use and Privacy Policy for
            engineering appraisal workspaces.
          </span>
        </label>

        <Button
          type="submit"
          variant="primary"
          loading={submitting}
          disabled={submitting || isAuthLoading}
          className="w-full"
        >
          {submitting ? 'Creating Account...' : 'Create Account'}
        </Button>
      </form>

      <p className="mt-4 text-center text-xs text-slate-600">
        Already have an account?{' '}
        <Link to="/login" className="font-medium text-blue-600 hover:underline">
          Sign In
        </Link>
      </p>
    </div>
  );
}
