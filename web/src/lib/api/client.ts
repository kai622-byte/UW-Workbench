/**
 * How the web app talks to the workbench API: the session, errors and the request
 * helpers every stage's calls use (`./account.ts`, `./submission.ts`, `./intake.ts`, …).
 */

/**
 * The session token travels in the workbench's own header, not `Authorization`, which
 * belongs to Azure's sign-in layer in front of the review links (plan, Step 1).
 */
const SESSION_HEADER = "X-Workbench-Session";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    /** The API's code for a refusal it names, such as `file_changed`. */
    readonly code: string | null = null,
    readonly hasDetail = true,
  ) {
    super(message);
  }
}

export function failureWords(error: unknown) {
  if (!(error instanceof ApiError && error.hasDetail && error.message)) return "The workbench did not answer.";
  return /[.!?]$/.test(error.message) ? error.message : error.message + ".";
}

export const installed = import.meta.env.MODE === "databricks"
  ? "databricks"
  : typeof document !== "undefined" && document.documentElement.dataset.workbench;
const TOKEN_KEY = "uw.session.token";
// A request belongs to the account that drew the page, even before a storage event arrives.
let loadedToken = installed || typeof localStorage === "undefined" ? null : localStorage.getItem(TOKEN_KEY);
let onChanged: (() => void) | null = null;
let leaving = false;
let onUnauthorised: (() => void) | null = null;

export const session = {
  get token(): string | null {
    return loadedToken;
  },
  set(token: string) {
    if (!installed) localStorage.setItem(TOKEN_KEY, token);
    loadedToken = token;
    leaving = false;
  },
  current() {
    if (leaving) return false;
    if (installed || loadedToken === localStorage.getItem(TOKEN_KEY)) return true;
    session.leave();
    return false;
  },
  leave() {
    if (!onChanged || leaving) return;
    // The page-hide handler cannot issue a request once the tab is leaving.
    if (installed && loadedToken) {
      void logout().catch(() => undefined);
      loadedToken = null;
    }
    leaving = true;
    onChanged();
  },
  onChanged(handler: () => void) {
    onChanged = handler;
    return () => { onChanged = null; };
  },
  forgetFiles() {
    opened = null;
    try {
      sessionStorage.removeItem("uw.open-files");
    } catch {
      // Storage may be unavailable in a restricted browser.
    }
  },
  clear() {
    session.forgetFiles();
    if (!installed && session.current()) localStorage.removeItem(TOKEN_KEY);
    loadedToken = null;
  },
  /** Called when the API rejects the session, so the app can return to sign-in. */
  onUnauthorised(handler: () => void) {
    onUnauthorised = handler;
  },
};

/*
 * The version guard (depth contract DP18), kept here so no screen has to remember it.
 * While a submission file is open (the file page or the review page is mounted), the
 * client holds its id and the version its screen was drawn from, and sends that version
 * with every changing request. When the API answers that the file has changed since,
 * the shell says so once and every query is fetched again.
 */
export const VERSION_HEADER = "X-Submission-Version";
export const FILE_CHANGED = "file_changed";
export const FILE_CHANGED_MESSAGE =
  "This file has changed since you opened it. It has been reloaded: check it and try again.";

const CHANGING = new Set(["POST", "PUT", "PATCH", "DELETE"]);

interface OpenFileState {
  id: string;
  /** The version to send; null while it is not known (no header is sent then). */
  version: number | null;
  /** The highest version seen: versions only rise, so an older answer never wins. */
  seen: number;
  token: number;
}

let opened: OpenFileState | null = null;
let openings = 0;
type Refusal = (submissionId: string, decision?: boolean) => void;
const changedListeners = new Set<Refusal>();
type RefreshFile = (submissionId: string) => Promise<void> | void;
const touchedListeners = new Set<RefreshFile>();

export const openFile = {
  /**
   * A page showing submission `id` is mounted. Returns the function that closes it, which
   * does nothing if another page has opened a file since (React mounts twice in StrictMode).
   */
  open(id: string): () => void {
    const token = ++openings;
    if (opened?.id !== id) opened = { id, version: null, seen: 0, token };
    else opened.token = token;
    return () => {
      if (opened?.token === token) opened = null;
    };
  },
  /** The open file's version as an answer gave it. */
  saw(id: string, version: number) {
    if (!opened || opened.id !== id || version < opened.seen) return;
    opened.version = version;
    opened.seen = version;
  },
  get current(): { id: string; version: number | null } | null {
    return opened ? { id: opened.id, version: opened.version } : null;
  },
  /** Called when the API refused a change because the open file had changed. */
  onChanged(listener: Refusal): () => void {
    changedListeners.add(listener);
    return () => changedListeners.delete(listener);
  },
  /**
   * Called after a change went through whose answer did not carry the file's new
   * version: the file should be fetched again so the next change sends the right one.
   */
  onTouched(listener: RefreshFile): () => void {
    touchedListeners.add(listener);
    return () => touchedListeners.delete(listener);
  },
};

/** Takes the open file's version from an answer that is (or holds) that submission. */
function noteVersion(body: unknown): boolean {
  if (!opened || typeof body !== "object" || body === null) return false;
  const candidates = [body, (body as { submission?: unknown }).submission];
  for (const candidate of candidates) {
    if (typeof candidate !== "object" || candidate === null) continue;
    const { id, version } = candidate as { id?: unknown; version?: unknown };
    if (id === opened.id && typeof version === "number") {
      openFile.saw(opened.id, version);
      return true;
    }
  }
  return false;
}

export async function request<T>(path: string, init: RequestInit = {}, decision = false): Promise<T> {
  const headers = new Headers(init.headers);
  if (session.token) headers.set(SESSION_HEADER, session.token);
  if (typeof init.body === "string")
    headers.set("Content-Type", "application/json");
  const changing = CHANGING.has((init.method ?? "GET").toUpperCase());
  const file = opened && (
    path.startsWith(`/submissions/${opened.id}/`) || path.startsWith("/facts/") || path.startsWith("/documents/")
  ) ? opened : null;
  if (changing && !headers.has(VERSION_HEADER) && file?.version != null) {
    headers.set(VERSION_HEADER, String(file.version));
  }
  const issued = session.token;
  const response = await send(path, { ...init, headers }, decision);
  // 204 No Content (a deletion) has no body to read.
  const body = response.status === 204 ? undefined : ((await response.json()) as T);
  checkSession(issued);
  const noted = noteVersion(body);
  if (changing && file && opened?.id === file.id && !noted) {
    // Further edits use the last displayed version until the refreshed file arrives.
    await Promise.all(Array.from(touchedListeners, (refresh) => refresh(file.id)));
    checkSession(issued);
  }
  return body as T;
}

function checkSession(issued: string | null) {
  if (issued !== session.token || !session.current()) throw new ApiError(401, "Session ended");
}

/** Sends a request and returns the response, or throws what the API said went wrong. */
async function send(path: string, init: RequestInit, decision = false): Promise<Response> {
  const issued = session.token;
  checkSession(issued);
  const response = await fetch(`/api${path}`, { ...init, cache: "no-store" });
  checkSession(issued);
  if (!response.ok) {
    if (response.status === 403 && issued && (
      path.startsWith("/config/") || path.startsWith("/agent/skill-files")
    ) && ["/approvals", "/cuo/skills"].includes(window.location.pathname)) {
      session.leave();
    }
    let message: string | undefined;
    let code: string | null = null;
    let submissionId: unknown;
    try {
      const body = (await response.json()) as { detail?: unknown; code?: unknown; submission_id?: unknown };
      if (typeof body.detail === "string") message = body.detail;
      if (typeof body.code === "string") code = body.code;
      submissionId = body.submission_id;
    } catch {
      // not JSON; keep the status text
    }
    checkSession(issued);
    if (response.status === 401 && issued) {
      session.clear();
      if (!installed) session.leave();
      onUnauthorised?.();
    }
    if (response.status === 409 && code === FILE_CHANGED && typeof submissionId === "string") {
      for (const listener of changedListeners) {
        if (decision) listener(submissionId, true);
        else listener(submissionId);
      }
    }
    throw new ApiError(response.status, message ?? response.statusText, code, !!message);
  }
  return response;
}

/**
 * A note that a person read something (a submission file opened). It changes no
 * submission, so the version guard neither sends the version nor fetches the file again.
 */
export async function postReading(path: string): Promise<void> {
  const headers = new Headers();
  if (session.token) headers.set(SESSION_HEADER, session.token);
  await send(path, { method: "POST", headers });
}

/** A stored file, fetched with the session token (an <a href> could not send it). */
export async function download(path: string): Promise<ArrayBuffer> {
  const headers = new Headers();
  if (session.token) headers.set(SESSION_HEADER, session.token);
  const issued = session.token;
  const bytes = await (await send(path, { headers })).arrayBuffer();
  checkSession(issued);
  return bytes;
}

export function logout(): Promise<void> {
  return request("/auth/logout", { method: "POST", keepalive: true });
}

export function post<T>(path: string, body?: unknown, version?: number): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: version === undefined ? undefined : { [VERSION_HEADER]: String(version) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

/** A decision reports its own refusal and uses the version the person saw at the click. */
export function decide<T>(path: string, body: object, version?: number) {
  return request<T>(path, {
    method: "POST",
    headers: version === undefined ? undefined : { [VERSION_HEADER]: String(version) },
    body: JSON.stringify(body),
  }, true);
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
