import { FormEvent, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ShieldCheck } from 'lucide-react';
import { Button } from '../components/ui/Button';
import { useDprSession } from '../context/DprSessionContext';
import { loginWithCredentials } from '../services/authService';

export function LoginPage() {
  const navigate = useNavigate();
  const { refreshCurrentUser } = useDprSession();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await loginWithCredentials(email.trim(), password);
      await refreshCurrentUser();
      navigate('/dashboard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to sign in.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto mt-10 max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="mb-5 flex items-center gap-2.5">
        <ShieldCheck className="h-6 w-6 text-slate-800" aria-hidden="true" />
        <div>
          <h1 className="text-lg font-semibold text-slate-900">
            Sign in to DPR Intelligence
          </h1>
          <p className="text-xs text-slate-500">
            Role-based engineering access (JWT session)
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
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-slate-600 focus:outline-none focus:ring-1 focus:ring-slate-600"
            placeholder="engineer@nhai.gov.in"
          />
        </div>

        <div>
          <label
            htmlFor="login-password"
            className="mb-1 block text-xs font-medium text-slate-700"
          >
            Password
          </label>
          <input
            id="login-password"
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-slate-600 focus:outline-none focus:ring-1 focus:ring-slate-600"
          />
        </div>

        <Button type="submit" disabled={submitting} className="w-full">
          {submitting ? 'Signing in...' : 'Sign in'}
        </Button>
      </form>
    </div>
  );
}
