import assert from 'node:assert/strict';
import fs from 'node:fs';
import module from 'node:module';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath, pathToFileURL } from 'node:url';

module.registerHooks({
  resolve(specifier, context, nextResolve) {
    if (
      (specifier.startsWith('./') || specifier.startsWith('../')) &&
      !path.extname(specifier) &&
      context.parentURL
    ) {
      const parentDir = path.dirname(fileURLToPath(context.parentURL));
      const tsPath = path.resolve(parentDir, `${specifier}.ts`);
      if (fs.existsSync(tsPath)) {
        return nextResolve(pathToFileURL(tsPath).href, context);
      }
    }
    return nextResolve(specifier, context);
  },
});

function createMemoryStorage() {
  const store = new Map();
  return {
    getItem(key) {
      return store.has(key) ? store.get(key) : null;
    },
    setItem(key, value) {
      store.set(key, String(value));
    },
    removeItem(key) {
      store.delete(key);
    },
    clear() {
      store.clear();
    },
  };
}

globalThis.window = {
  location: { origin: 'http://localhost:5173' },
  sessionStorage: createMemoryStorage(),
};

const api = await import('../src/services/api.ts');
const docService = await import('../src/services/documentService.ts');

test('buildAuthHeaders attaches Bearer token from sessionStorage only when present', () => {
  api.clearAuthToken();
  const unauthHeaders = api.buildAuthHeaders();
  assert.equal(unauthHeaders.get('Authorization'), null);

  api.setAuthToken('jwt-token-123');
  const authHeaders = api.buildAuthHeaders();
  assert.equal(authHeaders.get('Authorization'), 'Bearer jwt-token-123');
  api.clearAuthToken();
});

test('processDocumentWithProgress rejects locally with 401 when auth token is missing', async () => {
  api.clearAuthToken();
  let xhrConstructed = false;
  globalThis.XMLHttpRequest = class {
    constructor() {
      xhrConstructed = true;
    }
  };

  await assert.rejects(
    () => docService.processDocumentWithProgress(new Blob(['%PDF-1.4'])),
    (err) =>
      err instanceof api.ApiHttpError &&
      err.statusCode === 401 &&
      err.kind === 'unauthorized' &&
      /Authentication credentials were not provided/i.test(err.message),
  );
  assert.equal(xhrConstructed, false);
});

test('processDocumentWithProgress attaches Bearer token, handles 401 expiry notification, and retries with fresh token', async () => {
  api.clearAuthToken();
  let unauthorizedEvents = 0;
  const unsubscribe = api.subscribeToUnauthorized(() => {
    unauthorizedEvents += 1;
  });

  const capturedHeaders = [];
  let attempt = 0;

  globalThis.XMLHttpRequest = class {
    constructor() {
      this.upload = {};
      this.headers = {};
      this.status = 0;
      this.responseText = '';
    }
    open(method, url) {
      this.method = method;
      this.url = url;
    }
    setRequestHeader(name, value) {
      this.headers[name] = value;
    }
    getResponseHeader(name) {
      return name.toLowerCase() === 'content-type' ? 'application/json' : null;
    }
    send() {
      attempt += 1;
      capturedHeaders.push({ ...this.headers });
      this.upload.onprogress?.({ lengthComputable: true, loaded: 100, total: 100 });
      this.upload.onload?.();
      if (attempt === 1) {
        this.status = 401;
        this.responseText = JSON.stringify({
          detail: 'Invalid or expired authentication token.',
        });
      } else {
        this.status = 200;
        this.responseText = JSON.stringify({
          document_name: 'sample.pdf',
          file_size_bytes: 128,
          page_count: 1,
          total_characters: 42,
          pages: [{ page_number: 1, text: 'NH-753B DPR', char_count: 11 }],
          processed_at: '2026-12-06T00:00:00Z',
        });
      }
      this.onload?.();
    }
  };

  try {
    api.setAuthToken('expired-jwt-token');
    await assert.rejects(
      () => docService.processDocumentWithProgress(new Blob(['%PDF-1.4'])),
      (err) => err instanceof api.ApiHttpError && err.statusCode === 401,
    );
    assert.equal(capturedHeaders[0].Authorization, 'Bearer expired-jwt-token');
    assert.equal(api.getAuthToken(), null);
    assert.equal(unauthorizedEvents, 1);

    // Retry after signing in with fresh token
    api.setAuthToken('fresh-jwt-token');
    const result = await docService.processDocumentWithProgress(new Blob(['%PDF-1.4']));
    assert.equal(capturedHeaders[1].Authorization, 'Bearer fresh-jwt-token');
    assert.equal(result.document_name, 'sample.pdf');
    assert.equal(result.page_count, 1);
  } finally {
    unsubscribe();
    api.clearAuthToken();
  }
});

test('requestJson triggers unauthorized listener and clears token on 401', async () => {
  api.clearAuthToken();
  let unauthorizedEvents = 0;
  const unsubscribe = api.subscribeToUnauthorized(() => {
    unauthorizedEvents += 1;
  });

  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () =>
    new Response(JSON.stringify({ detail: 'Invalid or expired authentication token.' }), {
      status: 401,
      headers: { 'content-type': 'application/json' },
    });

  try {
    api.setAuthToken('stale-token');
    await assert.rejects(
      () => api.requestJson('/projects'),
      (err) => err instanceof api.ApiHttpError && err.statusCode === 401,
    );
    assert.equal(api.getAuthToken(), null);
    assert.equal(unauthorizedEvents, 1);
  } finally {
    globalThis.fetch = originalFetch;
    unsubscribe();
    api.clearAuthToken();
  }
});
