/** Client for the FastAPI backend. The URL is set per deploy in NEXT_PUBLIC_API_URL. */

export type Health = { status: "ok"; version: string; env: string };

export function apiBaseUrl(): string {
  return (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");
}

export async function fetchHealth(baseUrl: string, signal?: AbortSignal): Promise<Health> {
  const res = await fetch(`${baseUrl}/health`, { signal, cache: "no-store" });
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  const body: unknown = await res.json();
  if (
    typeof body !== "object" ||
    body === null ||
    (body as Health).status !== "ok" ||
    typeof (body as Health).version !== "string"
  ) {
    throw new Error("Unexpected response from backend");
  }
  return body as Health;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type ValidationItem = { loc?: (string | number)[]; msg?: string };

/** Turns FastAPI's error body into one sentence a person can act on. */
export function errorMessage(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as ValidationItem;
    const field = first.loc?.filter((p) => typeof p === "string" && p !== "body").pop();
    const msg = (first.msg ?? "is not valid").replace(/^Value error, /, "");
    return field ? `${String(field).replaceAll("_", " ")}: ${msg}` : msg;
  }
  if (status === 401) return "Please sign in.";
  if (status >= 500) return "The server had a problem. Please try again in a minute.";
  return `Request failed (${status}).`;
}

export type ApiOptions = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  json?: unknown;
  form?: FormData;
  baseUrl?: string;
  signal?: AbortSignal;
};

/** Calls the backend with the user's login token. */
export async function apiFetch<T>(path: string, token: string, opts: ApiOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Authorization: `Bearer ${token}` };
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.json);
  }
  let res: Response;
  try {
    res = await fetch(`${opts.baseUrl ?? apiBaseUrl()}${path}`, {
      method: opts.method ?? (body ? "POST" : "GET"),
      headers,
      body,
      signal: opts.signal,
      cache: "no-store",
    });
  } catch (err) {
    if ((err as Error)?.name === "AbortError") throw err;
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }
  if (res.status === 204) return undefined as T;
  const data: unknown = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, errorMessage(res.status, data));
  return data as T;
}
