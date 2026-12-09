import assert from 'node:assert/strict';
import test from 'node:test';
import {
  ApiHttpError,
  classifyApiHealthState,
  classifyHttpErrorKind,
  classifyNetworkOrCorsError,
  detectApiConfigurationError,
  parseErrorResponse,
  parseJsonResponse,
  resolveApiBaseUrl,
} from '../src/services/apiUtils.ts';

test('resolveApiBaseUrl normalizes trailing slashes, avoids duplicate /api/v1, and protects prod', () => {
  assert.equal(
    resolveApiBaseUrl('https://dpr-intelligence-api.onrender.com', true),
    'https://dpr-intelligence-api.onrender.com/api/v1',
  );
  assert.equal(
    resolveApiBaseUrl('https://dpr-intelligence-api.onrender.com/api/v1/', true),
    'https://dpr-intelligence-api.onrender.com/api/v1',
  );
  assert.equal(resolveApiBaseUrl('', false), 'http://127.0.0.1:8000/api/v1');
  assert.equal(resolveApiBaseUrl('', true), '');
});

test('detectApiConfigurationError rejects empty, relative, invalid, and self-origin URLs', () => {
  assert.match(detectApiConfigurationError('') ?? '', /not configured/i);
  assert.match(detectApiConfigurationError('/api/v1') ?? '', /relative path/i);
  assert.match(detectApiConfigurationError('not-a-url') ?? '', /valid absolute URL/i);
  assert.match(
    detectApiConfigurationError(
      'https://highwayauthority.vercel.app/api/v1',
      'https://highwayauthority.vercel.app',
    ) ?? '',
    /frontend origin/i,
  );
  assert.equal(
    detectApiConfigurationError(
      'https://dpr-intelligence-api.onrender.com/api/v1',
      'https://highwayauthority.vercel.app',
    ),
    null,
  );
});

test('parseJsonResponse rejects HTML SPA fallback instead of throwing raw SyntaxError', async () => {
  const htmlResponse = new Response('<!doctype html><html><body>SPA</body></html>', {
    status: 200,
    headers: { 'content-type': 'text/html; charset=utf-8' },
  });

  await assert.rejects(
    () => parseJsonResponse(htmlResponse),
    (err) => err instanceof ApiHttpError && err.kind === 'invalid_response',
  );

  const jsonResponse = new Response(JSON.stringify({ status: 'ok', version: '0.2.0' }), {
    status: 200,
    headers: { 'content-type': 'application/json' },
  });
  const parsed = await parseJsonResponse(jsonResponse);
  assert.equal(parsed.status, 'ok');
});

test('parseErrorResponse reports HTML proxy responses cleanly without raw HTML', async () => {
  const htmlError = new Response('<!DOCTYPE html><html>502 Bad Gateway</html>', {
    status: 502,
    headers: { 'content-type': 'text/html' },
  });
  const msg = await parseErrorResponse(htmlError, 'Health check failed');
  assert.match(msg, /Received HTML instead of JSON/);
  assert.doesNotMatch(msg, /<html>/);
});

test('classifyNetworkOrCorsError distinguishes CORS block from network unreachable', async () => {
  const corsErr = await classifyNetworkOrCorsError(
    'https://dpr-intelligence-api.onrender.com/api/v1',
    {
      currentOrigin: 'https://highwayauthority.vercel.app',
      isOnline: true,
      probeNoCors: async () => undefined,
    },
  );
  assert.equal(corsErr.kind, 'cors_error');
  assert.match(corsErr.message, /CORS/i);

  const netErr = await classifyNetworkOrCorsError(
    'https://dpr-intelligence-api.onrender.com/api/v1',
    {
      currentOrigin: 'https://highwayauthority.vercel.app',
      isOnline: true,
      probeNoCors: async () => {
        throw new TypeError('Failed to fetch');
      },
    },
  );
  assert.equal(netErr.kind, 'unreachable');

  const offlineErr = await classifyNetworkOrCorsError(
    'https://dpr-intelligence-api.onrender.com/api/v1',
    {
      currentOrigin: 'https://highwayauthority.vercel.app',
      isOnline: false,
    },
  );
  assert.equal(offlineErr.kind, 'unreachable');
  assert.match(offlineErr.message, /offline/i);
});

test('classifyApiHealthState distinguishes all API health failure states', () => {
  assert.equal(classifyApiHealthState(true, null, null), 'checking');
  assert.equal(classifyApiHealthState(false, { status: 'ok' }, null), 'healthy');
  assert.equal(classifyApiHealthState(false, { status: 'unhealthy' }, null), 'not_ready');
  assert.equal(
    classifyApiHealthState(false, null, new ApiHttpError('Missing URL', 0, 'unconfigured')),
    'unconfigured',
  );
  assert.equal(
    classifyApiHealthState(false, null, new ApiHttpError('Unauthorized', 401, 'unauthorized')),
    'unauthorized',
  );
  assert.equal(
    classifyApiHealthState(false, null, new ApiHttpError('HTML', 502, 'invalid_response')),
    'invalid_response',
  );
  assert.equal(
    classifyApiHealthState(false, null, new ApiHttpError('CORS', 0, 'cors_error')),
    'cors_error',
  );
  assert.equal(
    classifyApiHealthState(false, null, new ApiHttpError('Down', 0, 'unreachable')),
    'unreachable',
  );
  assert.equal(
    classifyApiHealthState(false, null, new ApiHttpError('500', 500, 'server_error')),
    'server_error',
  );
});

test('classifyHttpErrorKind and empty/422/403/404/500/503 error parsing', async () => {
  assert.equal(classifyHttpErrorKind(401), 'unauthorized');
  assert.equal(classifyHttpErrorKind(403), 'forbidden');
  assert.equal(classifyHttpErrorKind(404), 'http_error');
  assert.equal(classifyHttpErrorKind(422), 'http_error');
  assert.equal(classifyHttpErrorKind(500), 'server_error');
  assert.equal(classifyHttpErrorKind(502), 'not_ready');
  assert.equal(classifyHttpErrorKind(503), 'not_ready');
  assert.equal(classifyHttpErrorKind(504), 'not_ready');
  assert.equal(classifyHttpErrorKind(0), 'unreachable');

  const emptyResp = new Response('', { status: 500 });
  assert.equal(
    await parseErrorResponse(emptyResp, 'Request failed'),
    'Request failed (HTTP 500)',
  );

  const err422 = new Response(
    JSON.stringify({ detail: [{ loc: ['body', 'name'], msg: 'Field required' }] }),
    { status: 422, headers: { 'content-type': 'application/json' } },
  );
  assert.match(await parseErrorResponse(err422, 'Validation'), /body\.name: Field required/);

  const err500ReqId = new Response(
    JSON.stringify({ detail: 'Internal server error.', request_id: 'req-12345' }),
    { status: 500, headers: { 'content-type': 'application/json' } },
  );
  assert.equal(
    await parseErrorResponse(err500ReqId, 'Request failed'),
    'Internal server error. (Request ID: req-12345)',
  );
});
