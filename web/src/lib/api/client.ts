/**
 * How the web app talks to the workbench API: the session, errors and the request
 * helpers every stage's calls use (`./account.ts`, `./submission.ts`, `./intake.ts`, …).
 */

/**
 * The session token travels in the workbench's own header, not `Authorization`, which
 * belongs to Azure's sign-in layer in front of the review links (plan, Step 1).
 */
export const SESSION_HEADER = "X-Workbench-Session";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

const TOKEN_KEY = "uw.session.token";
let onUnauthorised: (() => void) | null = null;

export const session = {
  get token(): string | null {
    return localStorage.getItem(TOKEN_KEY);
  },
  set(token: string) {
    localStorage.setItem(TOKEN_KEY, token);
  },
  clear() {
    localStorage.removeItem(TOKEN_KEY);
  },
  /** Called when the API rejects the session, so the app can return to sign-in. */
  onUnauthorised(handler: () => void) {
    onUnauthorised = handler;
  },
};

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (session.token) headers.set(SESSION_HEADER, session.token);
  if (typeof init.body === "string")
    headers.set("Content-Type", "application/json");
  const response = await send(path, { ...init, headers });
  // 204 No Content (a deletion) has no body to read.
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Sends a request and returns the response, or throws what the API said went wrong. */
async function send(path: string, init: RequestInit): Promise<Response> {
  const response = await fetch(`/api${path}`, init);
  if (!response.ok) {
    let message = response.statusText;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      // not JSON; keep the status text
    }
    if (response.status === 401 && session.token) {
      session.clear();
      onUnauthorised?.();
    }
    throw new ApiError(response.status, message);
  }
  return response;
}

/** A stored file, fetched with the session token (an <a href> could not send it). */
export async function download(path: string): Promise<ArrayBuffer> {
  const headers = new Headers();
  if (session.token) headers.set(SESSION_HEADER, session.token);
  return (await send(path, { headers })).arrayBuffer();
}

export function post<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

export function queryString(params: object): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "" && value !== false)
      search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}
