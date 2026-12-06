import { FormEvent, useState } from 'react';
import { Link } from 'react-router-dom';
import { KeyRound } from 'lucide-react';
import { Button } from '../components/ui/Button';
import { requestPasswordReset } from '../services/authService';

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setMessage(null);
    try {
      const res = await requestPasswordReset(email.trim());
      setMessage(res.message);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Unable to process recovery request.',
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto mt-10 max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="mb-4 flex items-center gap-2.5">
        <KeyRound className="h-5 w-5 text-blue-600" />
        <div>
          <h1 className="text-lg font-semibold text-slate-900">
            Recover your password
          </h1>
          <p className="text-xs text-slate-500">
            Enter your registered email to receive a single-use reset link
          </p>
        </div>
      </div>

      {error && (
        <div role="alert" className="mb-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </div>
      )}
      {message && (
        <div role="status" className="mb-4 rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
          {message}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label htmlFor="forgot-email" className="mb-1 block text-xs font-medium text-slate-700">
            Email address
          </label>
          <input
            id="forgot-email"
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
            placeholder="engineer@nhai.gov.in"
          />
        </div>
        <Button type="submit" variant="primary" loading={submitting} className="w-full">
          Send Recovery Link
        </Button>
      </form>

      <p className="mt-4 text-center text-xs text-slate-600">
        Remembered your password?{' '}
        <Link to="/login" className="font-medium text-blue-600 hover:underline">
          Back to Sign In
        </Link>
      </p>
    </div>
  );
}
