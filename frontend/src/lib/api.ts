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
