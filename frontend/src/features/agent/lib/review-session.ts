/** One pending review-session fetch per document. No token cache. */
let pending: Promise<Response> | null = null;

export function requestReviewSession({ signal }: { signal?: AbortSignal } = {}): Promise<Response> {
  if (signal?.aborted) return Promise.reject(signal.reason ?? new DOMException('Aborted', 'AbortError'));
  if (!pending) {
    const request = fetch('/api/engineering/agent/review-session', { cache: 'no-store', signal: AbortSignal.timeout(15000) });
    pending = request;
    request.then(() => { if (pending === request) pending = null; },
      () => { if (pending === request) pending = null; });
  }
  const shared = pending;
  return new Promise((resolve, reject) => {
    const abort = () => { cleanup(); reject(signal?.reason ?? new DOMException('Aborted', 'AbortError')); };
    const cleanup = () => signal?.removeEventListener('abort', abort);
    signal?.addEventListener('abort', abort, { once: true });
    if (signal?.aborted) { abort(); return; }
    shared.then(response => { cleanup(); resolve(response.clone()); }, error => { cleanup(); reject(error); });
  });
}

/** Retry only a known pre-mutation CSRF rejection; never synthesize human intent. */
export async function fetchReviewMutation(
  input: string, init: RequestInit, options: { isCurrent: () => boolean; signal?: AbortSignal },
): Promise<Response> {
  // Capture before the first write; mutable bodies must still match at retry.
  const originalBody = init.body;
  const originalSignal = init.signal;
  const originalHeaders = new Headers(init.headers);
  const originalProject = originalHeaders.get('X-Project-ID');
  const originalToken = originalHeaders.get('X-Review-CSRF');
  const originalHuman = originalHeaders.get('X-Human-Review');
  const originalMethod = (init.method ?? 'GET').toUpperCase();
  const formEntries = originalBody instanceof FormData ? Array.from(originalBody.entries()) : null;
  const paramsValue = originalBody instanceof URLSearchParams ? originalBody.toString() : null;
  const first = await fetch(input, init);
  if (first.status !== 403) return first;
  // Recovery is browser-only; never infer a trusted origin in a non-browser host.
  const origin = globalThis.location?.origin;
  if (!origin || origin === 'null') return first;
  let target: URL;
  try { target = new URL(input, origin); } catch { return first; }
  if (!['POST', 'PUT'].includes(originalMethod) || target.origin !== origin
      || !target.pathname.startsWith('/api/engineering/agent/')
      || originalHuman !== 'confirmed' || !originalToken?.trim() || !originalProject?.trim()
      || options.signal?.aborted || init.signal?.aborted || !options.isCurrent()) return first;
  if (originalBody != null && typeof originalBody !== 'string'
      && !(originalBody instanceof FormData) && !(originalBody instanceof Blob)
      && !(originalBody instanceof URLSearchParams)) return first;
  const session = await requestReviewSession({ signal: options.signal });
  if (!session.ok) return first;
  const body = await session.json().catch(() => null);
  const fresh = body?.csrf_token;
  const currentHeaders = new Headers(init.headers);
  const formCurrent = originalBody instanceof FormData ? Array.from(originalBody.entries()) : null;
  const unchangedForm = !formEntries || (!!formCurrent && formEntries.length === formCurrent.length
    && formEntries.every(([key,value], index) => key === formCurrent[index][0] && value === formCurrent[index][1]));
  const unchangedParams = paramsValue === null || (originalBody instanceof URLSearchParams && originalBody.toString() === paramsValue);
  if (typeof fresh !== 'string' || !fresh.trim() || fresh === originalToken
      || options.signal?.aborted || init.signal?.aborted || !options.isCurrent()
      || init.body !== originalBody || init.signal !== originalSignal || originalSignal?.aborted || (init.method ?? 'GET').toUpperCase() !== originalMethod
      || currentHeaders.get('X-Project-ID') !== originalProject || currentHeaders.get('X-Review-CSRF') !== originalToken
      || currentHeaders.get('X-Human-Review') !== originalHuman || !unchangedForm || !unchangedParams) return first;
  currentHeaders.set('X-Review-CSRF', fresh);
  return fetch(input, { ...init, headers: currentHeaders });
}

/** Distinct action lifetimes: an old lease can never become valid again. */
export function createReviewLeaseSlot(initialKey: string) {
  type Lease = { key: string; valid: boolean };
  let current: Lease = { key: initialKey, valid: false };
  return {
    mount(key: string) {
      current.valid = false;
      const mounted: Lease = { key, valid: true };
      current = mounted;
      return () => { mounted.valid = false; };
    },
    capture() { return current; },
    isCurrent(lease: Lease, key: string) { return current === lease && lease.valid && current.key === key; },
  };
}

/** Busy belongs to one action lease; an old cleanup cannot release a new owner. */
export function createReviewBusySlot() {
  let owner: object | null = null;
  return {
    claim(lease: object) { owner = lease; },
    release(lease: object) { if (owner !== lease) return false; owner = null; return true; },
  };
}
