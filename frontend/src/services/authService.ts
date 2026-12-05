import { clearAuthToken, getAuthToken, requestJson, setAuthToken } from './api';

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  role: 'ADMIN' | 'ENGINEER' | 'REVIEWER' | 'VIEWER' | string;
  is_active: boolean;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: AuthUser;
}

export async function loginWithCredentials(
  email: string,
  password: string,
): Promise<TokenResponse> {
  const data = await requestJson<TokenResponse>(
    '/auth/login',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    },
    'Sign in failed',
  );
  setAuthToken(data.access_token);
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
  setAuthToken(data.access_token);
  return data;
}

export async function fetchCurrentUser(signal?: AbortSignal): Promise<AuthUser | null> {
  if (!getAuthToken()) {
    return null;
  }
  return requestJson<AuthUser>(
    '/auth/me',
    { signal },
    'Failed to load current user profile',
  );
}

export function logout(): void {
  clearAuthToken();
}
