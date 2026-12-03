// f017 c002 — one HTTP error interceptor → frappe-ui toast.
//
// frappe-ui 1.x calls the global `fetch` at request time and has no global
// error hook, so the SPA wraps `window.fetch` once. Every failed `/api/` call
// gives exactly one toast with the real Frappe message. `main.js` sets
// `fallbackErrorHandler` to a no-op so a resource with no `onError` does not
// add a second toast.

import { toast } from 'frappe-ui';

const DEFAULT_TEXT = {
  0: 'Could not reach the server. Check your connection.',
  401: 'Please sign in again.',
  403: "You don't have permission for that action.",
  404: 'The record no longer exists.',
  409: 'The record already exists.',
  4: 'The server refused the request.',
  5: 'Something went wrong on the server.',
};

function stripTags(text) {
  const el = document.createElement('div');
  el.innerHTML = text;
  return (el.textContent || '').trim();
}

// The first message of `_server_messages`, else the exception text without its
// `module.ExcType: ` prefix, else the exception type, else null.
export function extractDetail(body) {
  if (!body || typeof body !== 'object') return null;
  const raw = body._server_messages;
  if (typeof raw === 'string') {
    try {
      const items = JSON.parse(raw);
      for (const item of Array.isArray(items) ? items : [items]) {
        let message = item;
        if (typeof item === 'string') {
          try { message = JSON.parse(item).message ?? item; } catch (_) { message = item; }
        } else if (item && typeof item === 'object') {
          message = item.message;
        }
        if (typeof message === 'string' && message.trim()) return stripTags(message);
      }
    } catch (_) {
      // not JSON: fall through to the exception
    }
  }
  if (typeof body.exception === 'string' && body.exception.trim()) {
    return body.exception.replace(/^[\w.]+:\s*/, '').trim();
  }
  return body.exc_type || null;
}

export function toastFor(status, detail) {
  if (!status) {
    toast.error('Network error', { description: DEFAULT_TEXT[0] });
  } else if (status === 401) {
    toast.warning('Session expired', { description: DEFAULT_TEXT[401] });
  } else if (status === 403) {
    toast.error('Not allowed', { description: detail || DEFAULT_TEXT[403] });
  } else if (status === 404) {
    toast.error('Not found', { description: detail || DEFAULT_TEXT[404] });
  } else if (status === 409) {
    toast.error('Already exists', { description: detail || DEFAULT_TEXT[409] });
  } else if (status >= 500) {
    toast.error('Server error', { description: detail || DEFAULT_TEXT[5] });
  } else {
    toast.error('Could not save', { description: detail || DEFAULT_TEXT[4] });
  }
}

function requestUrl(input) {
  if (typeof input === 'string') return input;
  if (input instanceof URL) return input.href;
  return input?.url || '';
}

let installed = false;

export function installErrorInterceptors() {
  if (installed || typeof window === 'undefined' || typeof window.fetch !== 'function') return;
  installed = true;

  const origFetch = window.fetch.bind(window);
  window.fetch = async (input, init) => {
    const url = requestUrl(input);
    if (!url.includes('/api/')) return origFetch(input, init);

    let resp;
    try {
      resp = await origFetch(input, init);
    } catch (err) {
      if (err?.name !== 'AbortError') toastFor(0);
      throw err;
    }

    if (!resp.ok) {
      let detail = null;
      try {
        detail = extractDetail(await resp.clone().json());
      } catch (_) {
        // an HTML error page: no detail
      }
      toastFor(resp.status, detail);
    } else if (
      url.includes('/api/method/')
      && (resp.headers.get('content-type') || '').includes('text/html')
    ) {
      // Frappe answers an expired session with the login page.
      toastFor(401);
    }
    return resp;
  };
}
