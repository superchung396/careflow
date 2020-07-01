// Thin fetch wrapper: JSON in/out, bearer token, uniform error type.

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;

  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }

  /** Field-level messages from a 422 response, keyed by the last `loc` segment. */
  fieldErrors(): Record<string, string> {
    const errors = this.details["errors"];
    if (!Array.isArray(errors)) return {};
    const out: Record<string, string> = {};
    for (const e of errors as { loc?: unknown[]; msg?: string }[]) {
      const key = String(e.loc?.[e.loc.length - 1] ?? "form");
      out[key] = (e.msg ?? "Invalid value").replace(/^Value error, /, "");
    }
    return out;
  }
}

type TokenProvider = () => string | null;
type UnauthorizedHandler = () => void;

let getToken: TokenProvider = () => null;
let onUnauthorized: UnauthorizedHandler = () => {};

export function configureClient(opts: { token: TokenProvider; onUnauthorized: UnauthorizedHandler }) {
  getToken = opts.token;
  onUnauthorized = opts.onUnauthorized;
}

export type Query = Record<string, string | number | boolean | string[] | null | undefined>;

export function buildQuery(params?: Query): string {
  if (!params) return "";
  const qs = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) value.forEach((v) => qs.append(key, v));
    else qs.append(key, String(value));
  }
  const s = qs.toString();
  return s ? `?${s}` : "";
}

export async function request<T>(
  method: string,
  path: string,
  opts: { body?: unknown; query?: Query; signal?: AbortSignal } = {},
): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";

  let resp: Response;
  try {
    resp = await fetch(`${path}${buildQuery(opts.query)}`, {
      method,
      headers,
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      signal: opts.signal,
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError(0, "network_error", "Cannot reach the CareFlow API. Is the server running?");
  }

  if (resp.status === 204) return undefined as T;
  const text = await resp.text();
  const data = text ? safeJson(text) : undefined;

  if (!resp.ok) {
    const err = (data as { error?: { code?: string; message?: string; details?: Record<string, unknown> } })
      ?.error;
    if (resp.status === 401 && token) onUnauthorized();
    throw new ApiError(
      resp.status,
      err?.code ?? "http_error",
      err?.message ?? `Request failed (${resp.status})`,
      err?.details ?? {},
    );
  }
  return data as T;
}

function safeJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
}

export const api = {
  get: <T>(path: string, query?: Query, signal?: AbortSignal) => request<T>("GET", path, { query, signal }),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, { body }),
  patch: <T>(path: string, body?: unknown) => request<T>("PATCH", path, { body }),
};
