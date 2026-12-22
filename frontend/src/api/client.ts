const BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://localhost:8000";
export const apiBase = BASE;

export class ApiRequestError extends Error {
  constructor(message: string, public status: number, public code: string) { super(message); }
}

export type Params = Record<string, string | number | undefined | null>;

export function buildQuery(params?: Params): string {
  const q = new URLSearchParams();
  Object.entries(params ?? {}).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== "") q.set(k, String(v)); });
  const s = q.toString();
  return s ? `?${s}` : "";
}

async function request<T>(path: string, init: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, init);
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiRequestError(`Cannot reach the API at ${BASE}. Is the backend running?`, 0, "network_error");
  }
  if (!res.ok) {
    let message = `Request failed (${res.status})`; let code = "http_error";
    try {
      const body = await res.json();
      message = body?.error?.message ?? message; code = body?.error?.code ?? code;
      const details = body?.error?.details;
      if (Array.isArray(details) && details.length) {
        message += " " + details.map((d: { field?: string; message?: string }) => `${d.field ? d.field + ": " : ""}${d.message ?? ""}`).join(" · ");
      }
    } catch { /* non-JSON error body */ }
    throw new ApiRequestError(message, res.status, code);
  }
  return res.json() as Promise<T>;
}

export function apiGet<T>(path: string, params?: Params, signal?: AbortSignal): Promise<T> {
  return request<T>(`${path}${buildQuery(params)}`, { signal, headers: { Accept: "application/json" } });
}

export function apiPost<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  return request<T>(path, {
    method: "POST", signal, body: JSON.stringify(body),
    headers: { Accept: "application/json", "Content-Type": "application/json" },
  });
}
