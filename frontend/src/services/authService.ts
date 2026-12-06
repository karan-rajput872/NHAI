import {
  clearAuthToken,
  getAuthToken,
  getRefreshToken,
  isRememberMeEnabled,
  requestJson,
  setAuthToken,
  tryRefreshAccessToken,
} from './api';

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  role: 'ADMIN' | 'ENGINEER' | 'REVIEWER' | string;
  is_active: boolean;
  has_password?: boolean;
  auth_provider?: 'local' | 'google' | 'guest' | string;
  email_verified?: boolean;
  is_guest?: boolean;
  created_at?: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  refresh_token?: string | null;
  refresh_expires_in?: number | null;
  remember_me?: boolean;
  user: AuthUser;
}

export interface SessionItem {
  id: string;
  remember_me: boolean;
  user_agent: string | null;
  created_at: string;
  expires_at: string;
  last_used_at: string | null;
}

export interface SessionListResponse {
  items: SessionItem[];
  total_records: number;
}

export interface ActionStatusResponse {
  status: string;
  message: string;
  email_delivery_configured?: boolean | null;
}

export async function registerWithCredentials(payload: {
  full_name: string;
  email: string;
  password: string;
  confirm_password: string;
  accept_terms: boolean;
}): Promise<TokenResponse> {
  const data = await requestJson<TokenResponse>(
    '/auth/register',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
    'Account registration failed',
  );
  setAuthToken(data.access_token, data.refresh_token, Boolean(data.remember_me));
  return data;
}

export async function loginWithCredentials(
  email: string,
  password: string,
  rememberMe = false,
): Promise<TokenResponse> {
  const data = await requestJson<TokenResponse>(
    '/auth/login',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password, remember_me: rememberMe }),
    },
    'Sign in failed',
  );
  setAuthToken(
    data.access_token,
    data.refresh_token,
    Boolean(data.remember_me ?? rememberMe),
  );
  return data;
}

export async function loginWithGoogleCredential(
  idToken: string,
  rememberMe = true,
): Promise<TokenResponse> {
  const data = await requestJson<TokenResponse>(
    '/auth/google',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id_token: idToken, remember_me: rememberMe }),
    },
    'Google sign in failed',
  );
  setAuthToken(
    data.access_token,
    data.refresh_token,
    Boolean(data.remember_me ?? rememberMe),
  );
  return data;
}

export async function createGuestSession(): Promise<TokenResponse> {
  const data = await requestJson<TokenResponse>(
    '/auth/guest',
    {
      method: 'POST',
    },
    'Guest workspace initialization failed',
  );
  setAuthToken(data.access_token, null, false);
  return data;
}

export async function fetchCurrentUser(signal?: AbortSignal): Promise<AuthUser | null> {
  if (!getAuthToken() && getRefreshToken()) {
    await tryRefreshAccessToken();
  }
  if (!getAuthToken()) {
    return null;
  }
  return requestJson<AuthUser>(
    '/auth/me',
    { signal },
    'Failed to load current user profile',
  );
}

export async function logout(): Promise<void> {
  const refreshToken = getRefreshToken();
  clearAuthToken();
  if (refreshToken) {
    try {
      await requestJson<ActionStatusResponse>(
        '/auth/logout',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh_token: refreshToken }),
        },
        'Logout failed',
      );
    } catch {
      // Local credentials are already cleared.
    }
  }
}

export async function logoutAllSessions(): Promise<ActionStatusResponse> {
  const res = await requestJson<ActionStatusResponse>(
    '/auth/logout-all',
    { method: 'POST' },
    'Failed to revoke sessions',
  );
  clearAuthToken();
  return res;
}

export async function listActiveSessions(): Promise<SessionListResponse> {
  return requestJson<SessionListResponse>(
    '/auth/sessions',
    { method: 'GET' },
    'Failed to load active sessions',
  );
}

export async function revokeActiveSession(sessionId: string): Promise<ActionStatusResponse> {
  return requestJson<ActionStatusResponse>(
    `/auth/sessions/${encodeURIComponent(sessionId)}`,
    { method: 'DELETE' },
    'Failed to revoke session',
  );
}

export async function updateMyProfile(fullName: string): Promise<AuthUser> {
  return requestJson<AuthUser>(
    '/auth/me',
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ full_name: fullName }),
    },
    'Failed to update profile',
  );
}

export async function changeMyPassword(payload: {
  current_password?: string;
  new_password: string;
  confirm_password: string;
}): Promise<ActionStatusResponse> {
  return requestJson<ActionStatusResponse>(
    '/auth/change-password',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
    'Failed to change password',
  );
}

export async function requestPasswordReset(email: string): Promise<ActionStatusResponse> {
  return requestJson<ActionStatusResponse>(
    '/auth/forgot-password',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email }),
    },
    'Password recovery request failed',
  );
}

export async function confirmPasswordReset(payload: {
  token: string;
  new_password: string;
  confirm_password: string;
}): Promise<ActionStatusResponse> {
  return requestJson<ActionStatusResponse>(
    '/auth/reset-password',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
    'Password reset failed',
  );
}

export async function verifyEmailToken(token: string): Promise<AuthUser> {
  return requestJson<AuthUser>(
    '/auth/verify-email',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token }),
    },
    'Email verification failed',
  );
}

export async function resendVerificationEmail(): Promise<ActionStatusResponse> {
  return requestJson<ActionStatusResponse>(
    '/auth/resend-verification',
    { method: 'POST' },
    'Failed to resend verification email',
  );
}

export async function linkGoogleAccount(idToken: string): Promise<ActionStatusResponse> {
  return requestJson<ActionStatusResponse>(
    '/auth/google/link',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id_token: idToken, remember_me: isRememberMeEnabled() }),
    },
    'Failed to link Google account',
  );
}

export async function unlinkGoogleAccount(): Promise<ActionStatusResponse> {
  return requestJson<ActionStatusResponse>(
    '/auth/google/link',
    { method: 'DELETE' },
    'Failed to unlink Google account',
  );
}
