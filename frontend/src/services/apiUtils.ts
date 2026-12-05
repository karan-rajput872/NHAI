export type ApiErrorKind =
  | 'unauthorized'
  | 'forbidden'
  | 'not_ready'
  | 'invalid_response'
  | 'server_error'
  | 'unreachable'
  | 'http_error';

export type ApiHealthState =
  | 'checking'
  | 'healthy'
  | 'unauthorized'
  | 'not_ready'
  | 'invalid_response'
  | 'server_error'
  | 'unreachable';

export interface HealthPayloadLike {
  status?: string;
  database?: string;
  version?: string;
}

export function resolveApiBaseUrl(
  rawEnvUrl?: string,
  isProd = false,
): string {
  const trimmed = (rawEnvUrl ?? '').trim().replace(/\/+$/, '');
  if (!trimmed) {
    return isProd ? '/api/v1' : 'http://127.0.0.1:8000/api/v1';
  }
  if (trimmed.endsWith('/api/v1')) {
    return trimmed;
  }
  return `${trimmed}/api/v1`;
}

export class ApiHttpError extends Error {
  readonly statusCode: number;
  readonly kind: ApiErrorKind;

  constructor(
    message: string,
    statusCode: number,
    kind: ApiErrorKind = 'http_error',
  ) {
    super(message);
    this.name = 'ApiHttpError';
    this.statusCode = statusCode;
    this.kind = kind;
  }
}

export function classifyHttpErrorKind(statusCode: number): ApiErrorKind {
  if (statusCode === 401) return 'unauthorized';
  if (statusCode === 403) return 'forbidden';
  if (statusCode === 503) return 'not_ready';
  if (statusCode >= 500) return 'server_error';
  if (statusCode === 0) return 'unreachable';
  return 'http_error';
}

interface FastAPIValidationErrorItem {
  msg?: string;
  loc?: Array<string | number>;
}

export function extractApiErrorDetail(
  payload: unknown,
  fallbackMessage: string,
): string {
  if (!payload || typeof payload !== 'object') {
    return fallbackMessage;
  }

  const record = payload as { detail?: unknown; message?: unknown };
  if (typeof record.detail === 'string' && record.detail.trim()) {
    return record.detail;
  }

  if (Array.isArray(record.detail) && record.detail.length > 0) {
    const messages = record.detail
      .map((item) => {
        if (typeof item === 'string') return item;
        if (item && typeof item === 'object') {
          const err = item as FastAPIValidationErrorItem;
          const loc = Array.isArray(err.loc) ? err.loc.join('.') : '';
          if (err.msg && loc) return `${loc}: ${err.msg}`;
          if (err.msg) return err.msg;
        }
        return null;
      })
      .filter((msg): msg is string => Boolean(msg));

    if (messages.length > 0) {
      return messages.join('; ');
    }
  }

  if (typeof record.message === 'string' && record.message.trim()) {
    return record.message;
  }

  return fallbackMessage;
}

export function looksLikeHtmlPayload(text: string, contentType = ''): boolean {
  const lowerType = contentType.toLowerCase();
  if (lowerType.includes('text/html')) {
    return true;
  }
  const head = text.trimStart().slice(0, 64).toLowerCase();
  return head.startsWith('<!doctype') || head.startsWith('<html');
}

export async function parseErrorResponse(
  response: Response,
  fallbackPrefix: string,
): Promise<string> {
  const fallback = `${fallbackPrefix} (HTTP ${response.status})`;
  try {
    const contentType = response.headers.get('content-type') || '';
    const text = (await response.text()).trim();
    if (!text) {
      return fallback;
    }
    if (looksLikeHtmlPayload(text, contentType)) {
      return `${fallback}: Received HTML instead of JSON (check VITE_API_BASE_URL or backend proxy).`;
    }
    if (contentType.includes('application/json') || text.startsWith('{') || text.startsWith('[')) {
      const body: unknown = JSON.parse(text);
      return extractApiErrorDetail(body, fallback);
    }
    return `${fallback}: ${text.slice(0, 200)}`;
  } catch {
    return fallback;
  }
}

export async function parseJsonResponse<T>(response: Response): Promise<T> {
  const contentType = response.headers.get('content-type') || '';
  const text = await response.text();
  if (looksLikeHtmlPayload(text, contentType)) {
    throw new ApiHttpError(
      'Received HTML instead of JSON from the API. Verify VITE_API_BASE_URL points to the backend API.',
      response.status || 502,
      'invalid_response',
    );
  }
  try {
    return JSON.parse(text) as T;
  } catch {
    throw new ApiHttpError(
      'Backend returned malformed non-JSON response.',
      response.status || 502,
      'invalid_response',
    );
  }
}

export function classifyApiHealthState(
  isLoading: boolean,
  health: HealthPayloadLike | null | undefined,
  error: unknown,
): ApiHealthState {
  if (isLoading) {
    return 'checking';
  }
  if (error) {
    if (error instanceof ApiHttpError) {
      if (error.kind === 'unauthorized') return 'unauthorized';
      if (error.kind === 'not_ready') return 'not_ready';
      if (error.kind === 'invalid_response') return 'invalid_response';
      if (error.kind === 'server_error') return 'server_error';
      if (error.kind === 'unreachable') return 'unreachable';
    }
    return 'unreachable';
  }
  if (!health || typeof health !== 'object' || typeof health.status !== 'string') {
    return 'invalid_response';
  }
  if (health.status.toLowerCase() !== 'ok') {
    return 'not_ready';
  }
  return 'healthy';
}
