const BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://localhost:8000";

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

export async function apiGet<T>(path: string, params?: Params, signal?: AbortSignal): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}${buildQuery(params)}`, { signal, headers: { Accept: "application/json" } });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiRequestError(`Cannot reach the API at ${BASE}. Is the backend running?`, 0, "network_error");
  }
  if (!res.ok) {
    let message = `Request failed (${res.status})`; let code = "http_error";
    try {
      const body = await res.json();
      message = body?.error?.message ?? message; code = body?.error?.code ?? code;
    } catch { /* non-JSON error body */ }
    throw new ApiRequestError(message, res.status, code);
  }
  return res.json() as Promise<T>;
}
