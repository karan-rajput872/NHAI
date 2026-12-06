import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CheckCircle2, MailCheck } from 'lucide-react';
import { verifyEmailToken } from '../services/authService';

export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get('token') ?? '';
  const [status, setStatus] = useState<'loading' | 'success' | 'error'>(
    token ? 'loading' : 'error',
  );
  const [error, setError] = useState<string | null>(
    token ? null : 'Verification token is missing.',
  );

  useEffect(() => {
    if (!token) return;
    void verifyEmailToken(token)
      .then(() => setStatus('success'))
      .catch((err) => {
        setStatus('error');
        setError(err instanceof Error ? err.message : 'Verification failed.');
      });
  }, [token]);

  return (
    <div className="mx-auto mt-10 max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="mb-3 flex items-center gap-2.5">
        {status === 'success' ? (
          <CheckCircle2 className="h-6 w-6 text-emerald-600" />
        ) : (
          <MailCheck className="h-6 w-6 text-blue-600" />
        )}
        <h1 className="text-lg font-semibold text-slate-900">
          Email Verification
        </h1>
      </div>

      {status === 'loading' && (
        <p className="text-sm text-slate-600">Verifying your email address...</p>
      )}
      {status === 'success' && (
        <div className="space-y-3">
          <p className="text-sm text-emerald-800">
            Your email address has been verified successfully.
          </p>
          <Link to="/dashboard" className="inline-block text-sm font-medium text-blue-600 hover:underline">
            Continue to Dashboard &rarr;
          </Link>
        </div>
      )}
      {status === 'error' && (
        <div className="space-y-3">
          <p className="text-sm text-red-700">{error}</p>
          <Link to="/login" className="inline-block text-sm font-medium text-blue-600 hover:underline">
            Back to Sign In
          </Link>
        </div>
      )}
    </div>
  );
}
